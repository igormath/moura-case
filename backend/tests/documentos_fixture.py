import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, select
from sqlalchemy.orm import Session

from app.database import engine
from app.domain import Estado, Modal, Resultado, estado_pedido
from app.main import app
from app.models import (
    Decisao, Documento, PaisOrigem, PedidoCompra, TipoDocumento,
    UsuarioFornecedor, VersaoDocumento,
)
from app.seed_pdf import gerar_pdf

PDF = gerar_pdf("Envio de teste")
HISTORICO = gerar_pdf("Versao anterior")


class DocumentosFixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = cls.enterClassContext(TestClient(app))
        usuarios = cls.client.get("/auth/demo/users").json()
        cls.primeiro, cls.segundo = [u for u in usuarios if u["categoria"] == "fornecedor"]
        cls.aprovador, cls.outro_aprovador = [u for u in usuarios if u["categoria"] == "aprovador"]
        cls.headers = {}
        for usuario in usuarios:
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

    def preparar_pedido(self, fornecedor=None, **estados):
        with Session(engine) as db, db.begin():
            dono = db.get(UsuarioFornecedor, int((fornecedor or self.primeiro)["id"]))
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

    def consultar(self, rota, usuario=None):
        resposta = self.client.get(rota, headers=self.headers[(usuario or self.primeiro)["nome"]])
        resposta.raise_for_status()
        return resposta

    def historico(self, documento, usuario=None):
        return self.consultar(f"/documentos/{documento}/versoes", usuario).json()

    def estado_do_pedido(self):
        return self.consultar(f"/pedidos/{self.numero}").json()["estado"]

    def arquivos(self):
        return sorted(f.relative_to(self.raiz).as_posix() for f in self.raiz.rglob("*") if f.is_file())

    def disputar(self, *operacoes):
        barreira = Barrier(2, timeout=10)
        conexoes = []

        def antes_do_lock(conn, _cursor, statement, *args):
            if "FOR UPDATE OF pedidos_compra" in statement:
                conexoes.append(conn.connection.driver_connection.info.backend_pid)
                barreira.wait()

        event.listen(engine, "before_cursor_execute", antes_do_lock)
        try:
            with ThreadPoolExecutor(max_workers=2) as executor:
                tarefas = [executor.submit(operacao) for operacao in operacoes]
                resultados = [tarefa.result() for tarefa in tarefas]
        finally:
            event.remove(engine, "before_cursor_execute", antes_do_lock)
        self.assertEqual(len(set(conexoes)), 2)
        return resultados
