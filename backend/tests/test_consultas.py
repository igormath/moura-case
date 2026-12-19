import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import engine, get_session
from app.domain import Estado
from app.main import app
from app.models import Fornecedor, PedidoCompra, UsuarioFornecedor, VersaoDocumento
from app.security import AUDIENCE, ISSUER
from documentos_fixture import DocumentosFixture


class ConsultasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = cls.enterClassContext(TestClient(app))
        identidades = cls.client.get("/auth/demo/users").json()
        fornecedores = [item for item in identidades if item["categoria"] == "fornecedor"]
        aprovador = next(item for item in identidades if item["categoria"] == "aprovador")
        cls.usuarios = [*fornecedores, aprovador]
        cls.headers = []
        for usuario in cls.usuarios:
            login = cls.client.post("/auth/demo/login", json={
                "id": usuario["id"], "categoria": usuario["categoria"],
            })
            login.raise_for_status()
            cls.headers.append({"Authorization": "Bearer " + login.json()["access_token"]})

    def consultar(self, rota, usuario=2, headers=None):
        return self.client.get(rota, headers=self.headers[usuario] | (headers or {}))

    def obter(self, rota, usuario=2):
        resposta = self.consultar(rota, usuario)
        self.assertEqual(resposta.status_code, 200, resposta.text)
        self.assertIn("no-store", resposta.headers["cache-control"])
        return resposta.json()

    def documento(self, pedido, codigo):
        return next(doc for doc in self.obter(f"/pedidos/{pedido}")["documentos"] if doc["codigo"] == codigo)

    def verificar_oculto(self, rota_terceiro, rota_inexistente):
        terceiro = self.consultar(rota_terceiro, 0)
        inexistente = self.consultar(rota_inexistente, 0)
        self.assertEqual(terceiro.status_code, 404)
        self.assertEqual(terceiro.json(), inexistente.json())
        self.assertEqual(inexistente.status_code, 404)
        self.assertIn("no-store", terceiro.headers["cache-control"])

    def test_listagem_e_escopo(self):
        todos = self.obter("/pedidos")
        self.assertEqual(len(todos), 6)
        self.assertEqual(sorted(pedido["n_pedido"] for pedido in todos), [p["n_pedido"] for p in todos])
        for indice, usuario in enumerate(self.usuarios[:2]):
            pedidos = self.obter("/pedidos", indice)
            self.assertTrue(pedidos)
            self.assertEqual(pedidos, [p for p in todos if p["fornecedor"] == usuario["fornecedor"]])
        self.assertEqual({p["estado"] for p in todos}, {"APROVADO", "REJEITADO", "EM_ANALISE", "PENDENTE"})

    def test_autenticacao_em_todos_os_endpoints(self):
        agora = int(datetime.now(UTC).timestamp())
        expirado = jwt.encode({
            "sub": f"aprovador:{self.usuarios[2]['id']}", "role": "APROVADOR",
            "iss": ISSUER, "aud": AUDIENCE, "iat": agora - 60, "exp": agora - 1,
        }, app.state.tokens._key, algorithm="HS256")
        for rota in ("/pedidos", "/pedidos/4500012589", "/documentos/1/versoes", "/documentos/versoes/1/pdf"):
            for headers in ({}, {"Authorization": "Bearer invalido"}, {"Authorization": f"Bearer {expirado}"}):
                with self.subTest(rota=rota, autenticado=bool(headers)):
                    resposta = self.client.get(rota, headers=headers)
                    self.assertEqual(resposta.status_code, 401)
                    self.assertEqual(resposta.headers["www-authenticate"], "Bearer")

    def test_detalhe_e_obrigatoriedade(self):
        casos = {
            "4500012589": ({"BL", "CO"}, 4),
            "4500012590": ({"BL"}, 0),
            "4500012591": ({"AWB", "CO"}, 3),
            "4500012592": ({"AWB"}, 0),
            "4500012593": ({"CO"}, 3),
            "4500012594": (set(), 0),
        }
        for numero, (adicionais, aprovados) in casos.items():
            with self.subTest(numero=numero):
                rota = f"/pedidos/{numero}"
                detalhe = self.obter(rota)
                dono = next(i for i in (0, 1) if self.usuarios[i]["fornecedor"] == detalhe["fornecedor"])
                self.assertEqual(self.obter(rota, dono), detalhe)
                self.assertEqual(self.consultar(rota, 1 - dono).status_code, 404)
                docs = {doc["codigo"]: doc for doc in detalhe["documentos"]}
                self.assertEqual(docs.keys(), {"INVOICE", "PACKING_LIST", "BL", "AWB", "CO"})
                for doc in docs.values():
                    self.assertRegex(doc["id"], r"^[1-9][0-9]*$")
                    if doc["versao_atual"] is None:
                        self.assertEqual(doc["estado"], "PENDENTE")
                        self.assertIsNone(doc["decisao_atual"])
                obrigatorios = adicionais | {"INVOICE", "PACKING_LIST"}
                self.assertEqual({codigo for codigo, doc in docs.items() if doc["obrigatorio"]}, obrigatorios)
                self.assertEqual(detalhe["progresso_obrigatorio"], {"total": len(obrigatorios), "aprovados": aprovados})
        detalhe = self.obter("/pedidos/4500012589")
        self.assertEqual(detalhe["estado"], "APROVADO")
        awb = next(doc for doc in detalhe["documentos"] if doc["codigo"] == "AWB")
        self.assertFalse(awb["obrigatorio"])
        self.assertEqual(awb["estado"], "REJEITADO")
        self.assertTrue(awb["decisao_atual"]["motivo"])
        self.verificar_oculto("/pedidos/4500012590", "/pedidos/inexistente")

    def test_historico(self):
        invoice = self.documento("4500012589", "INVOICE")
        rota = f"/documentos/{invoice['id']}/versoes"
        versoes = self.obter(rota, 0)
        self.assertEqual(versoes, self.obter(rota))
        self.assertEqual([v["numero_versao"] for v in versoes], [2, 1])
        self.assertEqual([v["atual"] for v in versoes], [True, False])
        self.assertEqual([v["estado"] for v in versoes], ["APROVADO", "REJEITADO"])
        self.assertEqual(versoes[0]["id"], invoice["versao_atual"]["id"])
        self.assertEqual(versoes[0]["decisao"], invoice["decisao_atual"])
        self.assertEqual(versoes[1]["decisao"]["motivo"], "Dados divergentes no documento fictício.")
        for versao in versoes:
            self.assertEqual(versao["autor"], self.usuarios[0]["nome"])
            self.assertEqual(versao["decisao"]["aprovador"], self.usuarios[2]["nome"])
            self.assertRegex(versao["tamanho_bytes"], r"^[1-9][0-9]*$")
            self.assertNotIn("caminho_arquivo", versao)
        awb = self.documento("4500012591", "AWB")
        atual = self.obter(f"/documentos/{awb['id']}/versoes", 0)[0]
        self.assertEqual(atual["estado"], "EM_ANALISE")
        self.assertIsNone(atual["decisao"])
        pendente = self.documento("4500012594", "INVOICE")
        self.assertEqual(self.obter(f"/documentos/{pendente['id']}/versoes", 1), [])
        self.verificar_oculto(f"/documentos/{pendente['id']}/versoes", "/documentos/9223372036854775807/versoes")

    def test_pdf_conteudo_historico_e_escopo(self):
        raiz = Path(os.environ["UPLOAD_DIR"])
        for numero, dono in (("4500012589", 0), ("4500012590", 1)):
            doc = self.documento(numero, "INVOICE")
            for versao in self.obter(f"/documentos/{doc['id']}/versoes"):
                id = versao["id"]
                rota = f"/documentos/versoes/{id}/pdf"
                with Session(engine) as db:
                    caminho = db.get(VersaoDocumento, int(id)).caminho_arquivo
                conteudo = (raiz / caminho).read_bytes()
                for usuario in (dono, 2):
                    resposta = self.consultar(rota, usuario)
                    self.assertEqual(resposta.status_code, 200)
                    self.assertEqual(resposta.headers["content-type"], "application/pdf")
                    self.assertTrue(resposta.headers["content-disposition"].startswith("inline;"))
                    self.assertIn("no-store", resposta.headers["cache-control"])
                    self.assertEqual(resposta.content, conteudo)
                self.assertEqual(self.consultar(rota, 1 - dono).status_code, 404)
                parcial = self.consultar(rota, dono, {"Range": "bytes=0-7"})
                self.assertEqual(parcial.status_code, 206)
                self.assertEqual(parcial.content, conteudo[:8])
                self.assertEqual(self.consultar(f"/uploads/{caminho}", dono).status_code, 404)
                self.assertEqual(self.client.get(f"/uploads/{caminho}").status_code, 404)
        self.verificar_oculto(rota, "/documentos/versoes/9223372036854775807/pdf")
        self.assertEqual(self.consultar("/documentos/versoes/9223372036854775808/pdf").status_code, 404)

    def test_pdf_inconsistente(self):
        versao = self.documento("4500012589", "INVOICE")["versao_atual"]
        rota = f"/documentos/versoes/{versao['id']}/pdf"
        with TemporaryDirectory() as temporario:
            base = Path(temporario)
            uploads = base / "uploads"
            uploads.mkdir()
            externo = base / "externo.pdf"
            externo.write_bytes(b"externo")
            (uploads / "atalho.pdf").symlink_to(externo)
            for caminho in ("ausente.pdf", "../externo.pdf", "atalho.pdf", str(externo), "."):
                with self.subTest(caminho=caminho), Session(engine) as db, patch.dict(
                    os.environ, {"UPLOAD_DIR": str(uploads)}
                ):
                    registro = db.get(VersaoDocumento, int(versao["id"]))
                    registro.caminho_arquivo = caminho
                    # Mantém a alteração na sessão, sem flush ou mudança nos arquivos do seed.
                    with db.no_autoflush, patch.dict(app.dependency_overrides, {get_session: lambda: db}):
                        with self.assertLogs("app.pdfs", level="ERROR"):
                            resposta = self.consultar(rota, 0)
                    self.assertEqual(resposta.status_code, 500)
                    self.assertEqual(resposta.json(), {"detail": "PDF indisponível."})
                    self.assertIn("no-store", resposta.headers["cache-control"])

    def test_banco_indisponivel_e_swagger(self):
        with patch("app.consultas.pedidos_visiveis", side_effect=OperationalError(None, None, Exception())):
            self.assertEqual(self.consultar("/pedidos").status_code, 503)
        schema = self.client.get("/openapi.json").json()
        for caminho in ("/pedidos", "/pedidos/{n_pedido}", "/documentos/{id}/versoes", "/documentos/versoes/{id}/pdf"):
            self.assertEqual(schema["paths"][caminho]["get"]["security"], [{"HTTPBearer": []}])
        pdf = schema["paths"]["/documentos/versoes/{id}/pdf"]["get"]["responses"]["200"]
        self.assertIn("application/pdf", pdf["content"])
        self.assertEqual(self.client.get("/docs").status_code, 200)

    @staticmethod
    def selecionar(usuario):
        return {"id": str(usuario.id), "categoria": "fornecedor"}

    @unittest.skipUnless(os.getenv("MOURA_TEST_ISOLATED_DB") == "1", "Exige banco descartável.")
    def test_empresa_sem_pedidos_e_colega_do_autor(self):
        pedido = self.obter("/pedidos/4500012589")
        with engine.connect() as connection, connection.begin() as transaction:
            try:
                with Session(bind=connection, join_transaction_mode="rollback_only") as db:
                    empresa = db.scalar(select(Fornecedor).join(Fornecedor.pedidos).where(
                        PedidoCompra.n_pedido == pedido["n_pedido"],
                    ))
                    colega = UsuarioFornecedor(
                        id=2**63 - 2, nome="Colega", email="colega@example.test", fornecedor=empresa,
                    )
                    sem_pedidos = UsuarioFornecedor(
                        id=2**63 - 3, nome="Sem pedidos", email="sem-pedidos@example.test",
                        fornecedor=Fornecedor(id=2**63 - 3, nome="Empresa sem pedidos"),
                    )
                    db.add_all([colega, sem_pedidos])
                    db.flush()
                    with patch.dict(app.dependency_overrides, {get_session: lambda: db}):
                        tokens = [
                            self.client.post("/auth/demo/login", json=self.selecionar(usuario)).json()["access_token"]
                            for usuario in (colega, sem_pedidos)
                        ]
                        colega_headers, vazio_headers = [{"Authorization": f"Bearer {token}"} for token in tokens]
                        self.assertEqual(self.client.get("/pedidos", headers=vazio_headers).json(), [])
                        self.assertEqual(self.client.get("/pedidos/4500012589", headers=colega_headers).json(), pedido)
                        invoice = next(doc for doc in pedido["documentos"] if doc["codigo"] == "INVOICE")
                        historico = self.client.get(f"/documentos/{invoice['id']}/versoes", headers=colega_headers)
                        self.assertEqual(historico.status_code, 200)
                        self.assertNotEqual(historico.json()[0]["autor"], colega.nome)
                        id = historico.json()[0]["id"]
                        self.assertEqual(self.client.get(f"/documentos/versoes/{id}/pdf", headers=colega_headers).status_code, 200)
            finally:
                transaction.rollback()


@unittest.skipUnless(os.getenv("MOURA_TEST_ISOLATED_DB") == "1", "Exige PostgreSQL descartável.")
class DetalheConcorrenteTest(DocumentosFixture):
    def test_detalhe_usa_o_mesmo_snapshot_de_uma_decisao_concorrente(self):
        docs = self.preparar_pedido(INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.APROVADO)
        versao = self.historico(docs["INVOICE"])[0]
        rota = f"/pedidos/{self.numero}"
        leu_pedido = Event()
        confirmou_decisao = Event()
        conexoes = {}

        def apos_consulta(conn, _cursor, sql, parametros, *_args):
            if "FROM pedidos_compra" not in sql or self.numero not in parametros.values():
                return
            pid = conn.connection.driver_connection.info.backend_pid
            if "FOR UPDATE OF pedidos_compra" in sql:
                conexoes["escrita"] = pid
            elif not leu_pedido.is_set():
                conexoes["leitura"] = pid
                leu_pedido.set()
                self.assertTrue(confirmou_decisao.wait(10))

        event.listen(engine, "after_cursor_execute", apos_consulta)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                leitura = executor.submit(self.consultar, rota)
                try:
                    self.assertTrue(leu_pedido.wait(10))
                    decisao = self.client.post(
                        f"/documentos/versoes/{versao['id']}/decisao",
                        headers=self.headers[self.aprovador["nome"]],
                        json={"resultado": "APROVADO"},
                    )
                    self.assertEqual(decisao.status_code, 201, decisao.text)
                finally:
                    confirmou_decisao.set()
                anterior = leitura.result(timeout=10).json()
        finally:
            event.remove(engine, "after_cursor_execute", apos_consulta)

        self.assertNotEqual(conexoes["leitura"], conexoes["escrita"])
        self.assertEqual(anterior["estado"], "EM_ANALISE")
        self.assertEqual(anterior["progresso_obrigatorio"], {"total": 2, "aprovados": 1})
        invoice = next(doc for doc in anterior["documentos"] if doc["codigo"] == "INVOICE")
        self.assertEqual(invoice["estado"], "EM_ANALISE")
        self.assertIsNone(invoice["decisao_atual"])
        atual = self.consultar(rota).json()
        self.assertEqual(atual["estado"], "APROVADO")
        self.assertEqual(atual["progresso_obrigatorio"], {"total": 2, "aprovados": 2})
