import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from tempfile import SpooledTemporaryFile, TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pypdf import PdfWriter
from sqlalchemy import delete, event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import engine
from app.domain import Estado, Modal, Resultado, estado_pedido
from app.main import app
from app.models import (
    Aprovador, Decisao, Documento, PaisOrigem, PedidoCompra, TipoDocumento,
    UsuarioFornecedor, VersaoDocumento,
)
from app.seed_pdf import gerar_pdf
from app.uploads import validar_pdf

PDF = gerar_pdf("Envio de teste")
HISTORICO = gerar_pdf("Versao anterior")


@unittest.skipUnless(os.getenv("MOURA_TEST_ISOLATED_DB") == "1", "Exige PostgreSQL descartável.")
class UploadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = cls.enterClassContext(TestClient(app))
        usuarios = cls.client.get("/auth/demo/users").json()
        cls.primeiro, cls.segundo = [u for u in usuarios if u["categoria"] == "fornecedor"]
        cls.aprovador = next(u for u in usuarios if u["categoria"] == "aprovador")
        cls.headers = {}
        for usuario in (cls.primeiro, cls.segundo, cls.aprovador):
            resposta = cls.client.post("/auth/demo/login", json={
                "categoria": usuario["categoria"], "id": usuario["id"],
            })
            resposta.raise_for_status()
            cls.headers[usuario["nome"]] = {"Authorization": "Bearer " + resposta.json()["access_token"]}

    def setUp(self):
        self.raiz = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "UPLOAD_DIR": str(self.raiz), "MAX_UPLOAD_SIZE_BYTES": "10485760",
        }))
        self.numero = "teste-" + uuid4().hex[:14]
        self.addCleanup(self.limpar_pedido)

    def limpar_pedido(self):
        docs = select(Documento.id).where(Documento.n_pedido == self.numero)
        versoes = select(VersaoDocumento.id).where(VersaoDocumento.documento_id.in_(docs))
        with Session(engine) as db, db.begin():
            db.execute(delete(Decisao).where(Decisao.versao_documento_id.in_(versoes)))
            db.execute(delete(VersaoDocumento).where(VersaoDocumento.documento_id.in_(docs)))
            db.execute(delete(Documento).where(Documento.n_pedido == self.numero))
            db.execute(delete(PedidoCompra).where(PedidoCompra.n_pedido == self.numero))

    def preparar_pedido(self, **estados):
        with Session(engine) as db, db.begin():
            dono = db.get(UsuarioFornecedor, int(self.primeiro["id"]))
            pais = db.scalar(select(PaisOrigem).where(PaisOrigem.nome == "Estados Unidos"))
            tipos = {tipo.codigo: tipo for tipo in db.scalars(select(TipoDocumento))}
            pedido = PedidoCompra(
                n_pedido=self.numero, fornecedor=dono.fornecedor, pais_origem=pais,
                modal=Modal.RODOVIARIO, data=date(2026, 1, 1),
                estado=estado_pedido(Modal.RODOVIARIO, False, estados),
            )
            db.add(pedido)
            documentos = {}
            for codigo, estado in estados.items():
                documento = Documento(pedido=pedido, tipo=tipos[codigo])
                documentos[codigo] = documento
                db.add(documento)
                if estado == Estado.PENDENTE:
                    continue
                caminho = Path(self.numero) / codigo.lower() / "v1.pdf"
                (self.raiz / caminho).parent.mkdir(parents=True)
                (self.raiz / caminho).write_bytes(HISTORICO)
                versao = VersaoDocumento(
                    documento=documento, autor=dono, numero_versao=1, nome_arquivo="anterior.pdf",
                    caminho_arquivo=caminho.as_posix(), tamanho_bytes=len(HISTORICO),
                    enviado_em=datetime(2026, 1, 1, tzinfo=UTC),
                )
                db.add(versao)
                if estado in (Estado.APROVADO, Estado.REJEITADO):
                    db.add(Decisao(
                        versao=versao, aprovador_id=int(self.aprovador["id"]), resultado=Resultado(estado),
                        motivo="Corrigir os dados" if estado == Estado.REJEITADO else None,
                        decidido_em=datetime(2026, 1, 2, tzinfo=UTC),
                    ))
            db.flush()
            return {codigo: str(doc.id) for codigo, doc in documentos.items()}

    def enviar(self, documento, arquivo=("envio.pdf", PDF, "application/pdf"), usuario=None, **opcoes):
        if not opcoes:
            opcoes["files"] = {"arquivo": arquivo}
        return self.client.post(
            f"/documentos/{documento}/versoes",
            headers=self.headers[(usuario or self.primeiro)["nome"]], **opcoes,
        )

    def consultar(self, rota):
        resposta = self.client.get(rota, headers=self.headers[self.primeiro["nome"]])
        resposta.raise_for_status()
        return resposta

    def historico(self, documento):
        return self.consultar(f"/documentos/{documento}/versoes").json()

    def estado_do_pedido(self):
        return self.consultar(f"/pedidos/{self.numero}").json()["estado"]

    def arquivos(self):
        return sorted(f.relative_to(self.raiz).as_posix() for f in self.raiz.rglob("*") if f.is_file())

    def sucesso(self, resposta, numero, estado):
        self.assertEqual(resposta.status_code, 201, resposta.text)
        self.assertIn("no-store", resposta.headers["cache-control"])
        envio = resposta.json()
        self.assertEqual(envio["estado_documento"], "EM_ANALISE")
        self.assertEqual(envio["estado_pedido"], estado)
        versao = envio["versao"]
        self.assertEqual(versao["numero_versao"], numero)
        self.assertEqual(versao["autor"], self.primeiro["nome"])
        self.assertRegex(versao["id"], r"^[1-9][0-9]*$")
        self.assertNotIn("caminho_arquivo", versao)
        return versao

    def test_primeiro_envio_e_pdf_disponivel(self):
        docs = self.preparar_pedido(INVOICE=Estado.PENDENTE, PACKING_LIST=Estado.APROVADO)
        resposta = self.enviar(docs["INVOICE"], ("../../privado/Nota.PDF", PDF, "application/pdf"))
        versao = self.sucesso(resposta, 1, "EM_ANALISE")
        self.assertEqual(versao["nome_arquivo"], "Nota.PDF")
        self.assertEqual(versao["tamanho_bytes"], str(len(PDF)))
        with Session(engine) as db:
            registro = db.get(VersaoDocumento, int(versao["id"]))
            self.assertEqual(registro.enviado_por, int(self.primeiro["id"]))
            self.assertIsNotNone(registro.enviado_em)
            self.assertRegex(registro.caminho_arquivo, rf"^{self.numero}/invoice/v1-[a-f0-9-]+\.pdf$")
        self.assertEqual(self.consultar(f"/documentos/versoes/{versao['id']}/pdf").content, PDF)
        self.assertEqual(self.historico(docs["INVOICE"])[0]["estado"], "EM_ANALISE")
        self.assertIsNone(self.historico(docs["INVOICE"])[0]["decisao"])
        self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")

    def test_reenvio_preserva_decisao_pdf_autor_e_data_anteriores(self):
        docs = self.preparar_pedido(INVOICE=Estado.REJEITADO, PACKING_LIST=Estado.APROVADO)
        doc = docs["INVOICE"]
        anterior = self.historico(doc)[0]
        pdf = f"/documentos/versoes/{anterior['id']}/pdf"
        self.sucesso(self.enviar(doc), 2, "EM_ANALISE")
        atual, historico = self.historico(doc)
        self.assertEqual(historico, {**anterior, "atual": False})
        self.assertEqual(historico["decisao"]["motivo"], "Corrigir os dados")
        self.assertEqual(self.consultar(pdf).content, HISTORICO)
        self.assertEqual(self.consultar(f"/documentos/versoes/{atual['id']}/pdf").content, PDF)
        self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")

    def test_prioridades_e_documento_opcional(self):
        docs = self.preparar_pedido(
            INVOICE=Estado.REJEITADO, PACKING_LIST=Estado.PENDENTE, AWB=Estado.REJEITADO,
        )
        self.sucesso(self.enviar(docs["AWB"]), 2, "REJEITADO")
        self.sucesso(self.enviar(docs["INVOICE"]), 2, "PENDENTE")
        self.sucesso(self.enviar(docs["PACKING_LIST"]), 1, "EM_ANALISE")
        self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")

    def test_outro_obrigatorio_rejeitado_tem_prioridade(self):
        docs = self.preparar_pedido(INVOICE=Estado.REJEITADO, PACKING_LIST=Estado.REJEITADO)
        self.sucesso(self.enviar(docs["INVOICE"]), 2, "REJEITADO")
        self.assertEqual(self.estado_do_pedido(), "REJEITADO")

    def test_conflitos_e_autorizacao(self):
        docs = self.preparar_pedido(INVOICE=Estado.APROVADO, PACKING_LIST=Estado.EM_ANALISE)
        arquivo_antes = self.arquivos()
        for doc in docs.values():
            self.assertEqual(self.enviar(doc, usuario=self.segundo).status_code, 404)
            self.assertEqual(self.enviar(doc, usuario=self.aprovador).status_code, 403)
            self.assertEqual(self.enviar(doc).status_code, 409)
        self.assertEqual(self.enviar("9223372036854775807").status_code, 404)
        rota = f"/documentos/{docs['INVOICE']}/versoes"
        for headers in ({}, {"Authorization": "Bearer invalido"}):
            resposta = self.client.post(rota, headers=headers)
            self.assertEqual(resposta.status_code, 401)
            self.assertEqual(resposta.headers["www-authenticate"], "Bearer")
        self.assertEqual(arquivo_antes, self.arquivos())

    def test_revalida_escopo_apos_validacao(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]

        def transferir_pedido(*args):
            dados = validar_pdf(*args)
            with Session(engine) as db, db.begin():
                pedido = db.get(PedidoCompra, self.numero)
                pedido.fornecedor_id = db.get(UsuarioFornecedor, int(self.segundo["id"])).fornecedor_id
            return dados

        with patch("app.uploads.validar_pdf", side_effect=transferir_pedido):
            self.assertEqual(self.enviar(doc).status_code, 404)
        self.assertEqual(self.arquivos(), [])

    def test_arquivos_incompativeis_e_formulario_exclusivo(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]
        protegido = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.encrypt("senha fictícia", algorithm="AES-256")
        writer.write(protegido)
        sem_paginas = BytesIO()
        PdfWriter().write(sem_paginas)

        arquivos = [
            (("vazio.pdf", b"", "application/pdf"), 422),
            (("texto.pdf", b"outro formato", "application/pdf"), 422),
            (("corrompido.pdf", b"%PDF-1.7\nfragments\n", "application/pdf"), 422),
            (("protegido.pdf", protegido.getvalue(), "application/pdf"), 422),
            (("sem-paginas.pdf", sem_paginas.getvalue(), "application/pdf"), 422),
            (("nota.pdf", PDF, "text/plain"), 415),
            (("nota.txt", PDF, "application/pdf"), 415),
            (("a" * 252 + ".pdf", PDF, "application/pdf"), 422),
        ]
        for arquivo, status in arquivos:
            with self.subTest(nome=arquivo[0]):
                resposta = self.enviar(doc, arquivo)
                self.assertEqual(resposta.status_code, status, resposta.text)

        parte = ("nota.pdf", PDF, "application/pdf")
        for partes in (
            [("outro_campo", parte)],
            [("arquivo", parte), ("arquivo", parte)],
            [("arquivo", parte), ("autor_id", (None, "2"))],
        ):
            self.assertEqual(self.enviar(doc, files=partes).status_code, 422)
        cabecalho = self.headers[self.primeiro["nome"]] | {"Content-Type": "multipart/form-data; boundary=teste"}
        rota = f"/documentos/{doc}/versoes"
        for corpo in (b"", b"--teste\r\nContent-Disposition: form-data; name=arquivo; filename=nota.pdf\r\n\r\n" + PDF):
            self.assertEqual(self.client.post(rota, headers=cabecalho, content=corpo).status_code, 422)
        self.assertEqual(self.historico(doc), [])
        self.assertEqual(self.arquivos(), [])

    def test_fecha_arquivo_temporario_de_parte_truncada(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]
        headers = self.headers[self.primeiro["nome"]] | {"Content-Type": "multipart/form-data; boundary=teste"}
        corpo = b"--teste\r\nContent-Disposition: form-data; name=arquivo; filename=nota.pdf\r\n\r\n" + PDF
        with SpooledTemporaryFile() as temporario, patch(
            "starlette.formparsers.SpooledTemporaryFile", return_value=temporario,
        ) as criar_temporario:
            resposta = self.client.post(f"/documentos/{doc}/versoes", headers=headers, content=corpo)
            self.assertEqual(resposta.status_code, 422)
            criar_temporario.assert_called_once()
            self.assertTrue(temporario.closed)

    def test_pdf_legivel_sem_senha_e_nome_tratado(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]
        conteudo = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.encrypt("", owner_password="senha fictícia", algorithm="AES-256")
        writer.write(conteudo)
        resposta = self.enviar(doc, ("pasta\\outra\\a\u202eb.pdf", conteudo.getvalue(), "application/pdf"))
        versao = self.sucesso(resposta, 1, "PENDENTE")
        self.assertEqual(versao["nome_arquivo"], "ab.pdf")

    def test_limite_real_do_arquivo_e_do_corpo_sem_content_length(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]
        rota = f"/documentos/{doc}/versoes"
        with patch.dict(os.environ, {"MAX_UPLOAD_SIZE_BYTES": str(len(PDF))}):
            resposta = self.enviar(doc, ("grande.pdf", PDF + b"x", "application/pdf"))
            self.assertEqual(resposta.status_code, 413, resposta.text)
            cabecalho = self.headers[self.primeiro["nome"]] | {"Content-Type": "multipart/form-data; boundary=teste"}
            inicio = (
                b"--teste\r\nContent-Disposition: form-data; name=arquivo; filename=nota.pdf\r\n"
                b"Content-Type: application/pdf\r\n\r\n"
            )
            for tamanho_declarado in (None, "10"):
                headers = cabecalho if tamanho_declarado is None else cabecalho | {"Content-Length": tamanho_declarado}
                blocos = iter((inicio + PDF, b"x" * (64 * 1024), b"\r\n--teste--\r\n"))
                resposta = self.client.post(rota, headers=headers, content=blocos)
                self.assertEqual(resposta.status_code, 413, resposta.text)
            self.assertEqual(self.arquivos(), [])
            self.sucesso(self.enviar(doc), 1, "PENDENTE")

    def disputar(self, *docs):
        barreira = Barrier(2, timeout=10)
        conexoes = []

        def antes_do_lock(conn, _cursor, statement, *args):
            if "FOR UPDATE OF pedidos_compra" in statement:
                conexoes.append(conn.connection.driver_connection.info.backend_pid)
                barreira.wait()

        event.listen(engine, "before_cursor_execute", antes_do_lock)
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                resultados = list(executor.map(self.enviar, docs))
        finally:
            event.remove(engine, "before_cursor_execute", antes_do_lock)
        self.assertEqual(len(set(conexoes)), 2)
        return resultados

    def test_concorrencia_no_mesmo_documento_pendente(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]
        respostas = self.disputar(doc, doc)
        self.assertEqual(sorted(r.status_code for r in respostas), [201, 409])
        self.assertEqual([v["numero_versao"] for v in self.historico(doc)], [1])
        self.assertEqual(len(self.arquivos()), 1)

    def test_concorrencia_no_mesmo_documento_rejeitado(self):
        doc = self.preparar_pedido(INVOICE=Estado.REJEITADO)["INVOICE"]
        anterior = self.historico(doc)[0]
        respostas = self.disputar(doc, doc)
        self.assertEqual(sorted(r.status_code for r in respostas), [201, 409])
        self.assertEqual([v["numero_versao"] for v in self.historico(doc)], [2, 1])
        self.assertEqual(self.historico(doc)[1], {**anterior, "atual": False})
        self.assertEqual(len(self.arquivos()), 2)

    def test_concorrencia_em_documentos_distintos_do_mesmo_pedido(self):
        docs = self.preparar_pedido(INVOICE=Estado.PENDENTE, PACKING_LIST=Estado.REJEITADO)
        respostas = self.disputar(docs["INVOICE"], docs["PACKING_LIST"])
        self.assertEqual([r.status_code for r in respostas], [201, 201])
        self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")
        self.assertEqual(len(self.arquivos()), 3)

    def test_falha_de_escrita_e_colisao_preservam_historico(self):
        doc = self.preparar_pedido(INVOICE=Estado.REJEITADO)["INVOICE"]
        anterior = self.historico(doc)
        arquivos = self.arquivos()

        def escrita_parcial(_origem, destino, **_opcoes):
            destino.write(b"parcial")
            raise OSError("falha de escrita")

        with patch("app.uploads.copyfileobj", side_effect=escrita_parcial), self.assertLogs("app.uploads"):
            self.assertEqual(self.enviar(doc).status_code, 500)
        self.assertEqual(self.arquivos(), arquivos)

        sufixo = UUID(int=1)
        colisao = self.raiz / self.numero / "invoice" / f"v2-{sufixo}.pdf"
        colisao.write_bytes(b"arquivo preexistente")
        with patch("app.uploads.uuid4", return_value=sufixo), self.assertLogs("app.uploads"):
            self.assertEqual(self.enviar(doc).status_code, 500)
        self.assertEqual(colisao.read_bytes(), b"arquivo preexistente")
        self.assertEqual(self.historico(doc), anterior)

    def test_falha_sql_antes_do_commit_compensa_arquivo(self):
        doc = self.preparar_pedido(INVOICE=Estado.REJEITADO, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        antes = self.historico(doc)
        arquivos = self.arquivos()

        def falhar_no_estado(conn, _cursor, statement, *args):
            if statement.startswith("UPDATE pedidos_compra"):
                conn.exec_driver_sql("SELECT 1/0")

        event.listen(engine, "before_cursor_execute", falhar_no_estado)
        try:
            with self.assertLogs("app.main"):
                self.assertEqual(self.enviar(doc).status_code, 500)
        finally:
            event.remove(engine, "before_cursor_execute", falhar_no_estado)
        self.assertEqual(self.historico(doc), antes)
        self.assertEqual(self.arquivos(), arquivos)
        self.assertEqual(self.estado_do_pedido(), "REJEITADO")

    def test_commit_confirmado_sem_resposta_preserva_novo_pdf(self):
        doc = self.preparar_pedido(INVOICE=Estado.REJEITADO)["INVOICE"]
        commit = Session.commit

        def resposta_perdida(db):
            commit(db)
            raise OperationalError(None, None, Exception("confirmação perdida"))

        with patch.object(Session, "commit", resposta_perdida), self.assertLogs("app.uploads"):
            self.assertEqual(self.enviar(doc).status_code, 503)
        atual, anterior = self.historico(doc)
        self.assertEqual(atual["numero_versao"], 2)
        self.assertEqual(self.consultar(f"/documentos/versoes/{atual['id']}/pdf").content, PDF)
        self.assertEqual(self.consultar(f"/documentos/versoes/{anterior['id']}/pdf").content, HISTORICO)
        self.assertEqual(len(self.arquivos()), 2)

    def test_commit_incerto_sem_registro_preserva_arquivo(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE)["INVOICE"]
        erro = OperationalError(None, None, Exception("conexão perdida"))
        with patch.object(Session, "commit", side_effect=erro), self.assertLogs("app.uploads"):
            self.assertEqual(self.enviar(doc).status_code, 503)
        self.assertEqual(self.historico(doc), [])
        self.assertEqual(len(self.arquivos()), 1)

    def test_contrato_openapi(self):
        post = self.client.get("/openapi.json").json()["paths"]["/documentos/{id}/versoes"]["post"]
        self.assertEqual(post["security"], [{"HTTPBearer": []}])
        dados = post["requestBody"]["content"]["multipart/form-data"]["schema"]
        self.assertEqual(dados["properties"], {"arquivo": {"type": "string", "format": "binary"}})
        self.assertIn("201", post["responses"])
