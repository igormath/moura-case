import os
import unittest
from datetime import UTC, datetime
from functools import partial
from unittest.mock import patch

import jwt
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import engine
from app.domain import Estado
from app.main import app
from app.models import Decisao
from app.security import AUDIENCE, ISSUER
from app.seed_pdf import gerar_pdf

from documentos_fixture import DocumentosFixture, PDF


@unittest.skipUnless(os.getenv("MOURA_TEST_ISOLATED_DB") == "1", "Exige PostgreSQL descartável.")
class DecisaoTest(DocumentosFixture):
    def decidir(self, versao, resultado="APROVADO", *, usuario=None, headers=None, **dados):
        if headers is None:
            headers = self.headers[(usuario or self.aprovador)["nome"]]
        return self.client.post(
            f"/documentos/versoes/{versao}/decisao", headers=headers,
            json={"resultado": resultado, **dados},
        )

    def sucesso(self, resposta, versao, estado_doc, estado_pedido, motivo=None, aprovador=None):
        self.assertEqual(resposta.status_code, 201, resposta.text)
        self.assertIn("no-store", resposta.headers["cache-control"])
        aprovador = aprovador or self.aprovador
        corpo = resposta.json()
        self.assertEqual(corpo["estado_documento"], estado_doc)
        self.assertEqual(corpo["estado_pedido"], estado_pedido)
        decisao = corpo["decisao"]
        self.assertRegex(decisao["id"], r"^[1-9][0-9]*$")
        self.assertEqual(decisao["versao_documento_id"], versao)
        self.assertEqual(decisao["aprovador_id"], aprovador["id"])
        self.assertEqual(decisao["aprovador"], aprovador["nome"])
        self.assertEqual(decisao["resultado"], estado_doc)
        self.assertEqual(decisao["motivo"], motivo)
        return decisao

    def registros(self, versao):
        with Session(engine) as db:
            return list(db.scalars(select(Decisao).where(Decisao.versao_documento_id == int(versao))))

    def test_aprova_o_ultimo_obrigatorio_e_grava_autor_e_horario(self):
        doc = self.preparar_pedido(INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        versao = self.historico(doc)[0]["id"]
        antes = datetime.now(UTC)
        decisao = self.sucesso(
            self.decidir(versao, usuario=self.outro_aprovador),
            versao, "APROVADO", "APROVADO", aprovador=self.outro_aprovador,
        )
        gravado, = self.registros(versao)
        data = datetime.fromisoformat(decisao["decidido_em"])
        self.assertLessEqual(antes, data)
        self.assertLessEqual(data, datetime.now(UTC))
        self.assertEqual(data, gravado.decidido_em)
        self.assertEqual(gravado.aprovador_id, int(self.outro_aprovador["id"]))
        detalhe = self.consultar(f"/pedidos/{self.numero}").json()
        self.assertEqual(detalhe["progresso_obrigatorio"], {"total": 2, "aprovados": 2})

    def test_valida_campos_e_rejeita_tentativas_de_substituir_autoria(self):
        doc = self.preparar_pedido(INVOICE=Estado.EM_ANALISE)["INVOICE"]
        versao = self.historico(doc)[0]["id"]
        for motivo in ({}, {"motivo": ""}, {"motivo": " \n\t\u00a0 "}, {"motivo": None}, {"motivo": 12},
                       {"motivo": "inválido\x00"}):
            self.assertEqual(self.decidir(versao, "REJEITADO", **motivo).status_code, 422)
        self.assertEqual(self.decidir(versao, "PENDENTE").status_code, 422)
        for campo, valor in {"aprovador_id": "2", "decidido_em": "2000-01-01", "versao_documento_id": "2",
                             "estado_documento": "APROVADO", "estado_pedido": "APROVADO"}.items():
            self.assertEqual(self.decidir(versao, **{campo: valor}).status_code, 422)
        self.assertEqual(self.registros(versao), [])
        self.sucesso(self.decidir(versao, motivo=" \n "), versao, "APROVADO", "PENDENTE")

    def test_autorizacao_versao_ausente_e_acesso_a_outra_empresa(self):
        doc = self.preparar_pedido(fornecedor=self.segundo, INVOICE=Estado.EM_ANALISE)["INVOICE"]
        versao = self.historico(doc, self.segundo)[0]["id"]
        now = int(datetime.now(UTC).timestamp())
        expirado = jwt.encode({
            "sub": "aprovador:" + self.aprovador["id"], "role": "APROVADOR",
            "iss": ISSUER, "aud": AUDIENCE, "iat": now - 60, "exp": now - 1,
        }, app.state.tokens._key, algorithm="HS256")
        for headers in ({}, {"Authorization": "Bearer invalido"}, {"Authorization": "Bearer " + expirado}):
            resposta = self.decidir(versao, headers=headers)
            self.assertEqual(resposta.status_code, 401)
            self.assertEqual(resposta.headers["www-authenticate"], "Bearer")
        for fornecedor in (self.primeiro, self.segundo):
            self.assertEqual(self.decidir(versao, usuario=fornecedor).status_code, 403)
        self.assertEqual(self.decidir("9223372036854775807").status_code, 404)
        self.sucesso(self.decidir(versao, motivo=" Conferido "), versao, "APROVADO", "PENDENTE", "Conferido")

    def test_rejeicao_prioritaria_e_opcionais_preservam_estado_geral(self):
        docs = self.preparar_pedido(
            INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.PENDENTE,
            BL=Estado.EM_ANALISE, AWB=Estado.EM_ANALISE,
        )
        invoice, bl, awb = (self.historico(docs[codigo])[0]["id"] for codigo in ("INVOICE", "BL", "AWB"))
        self.sucesso(self.decidir(bl, "REJEITADO", motivo="Incidência opcional"), bl, "REJEITADO", "PENDENTE",
                     "Incidência opcional")
        self.sucesso(self.decidir(invoice, "REJEITADO", motivo=" Divergência "), invoice, "REJEITADO", "REJEITADO",
                     "Divergência")
        self.sucesso(self.decidir(awb), awb, "APROVADO", "REJEITADO")
        self.assertEqual(self.estado_do_pedido(), "REJEITADO")

    def test_ciclo_completo_preserva_pdfs_versoes_e_decisoes(self):
        doc = self.preparar_pedido(INVOICE=Estado.PENDENTE, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        envio = self.enviar(doc)
        self.assertEqual(envio.status_code, 201, envio.text)
        primeira = envio.json()["versao"]
        self.assertEqual(envio.json()["estado_documento"], "EM_ANALISE")
        pdf1 = f"/documentos/versoes/{primeira['id']}/pdf"
        self.assertEqual(self.consultar(pdf1, self.aprovador).content, PDF)

        self.sucesso(self.decidir(primeira["id"], "REJEITADO", motivo="Corrigir o valor"),
                     primeira["id"], "REJEITADO", "REJEITADO", "Corrigir o valor")
        anterior = self.historico(doc)[0]
        self.assertEqual(anterior["decisao"]["motivo"], "Corrigir o valor")
        self.assertEqual(self.decidir(primeira["id"]).status_code, 409)
        self.assertEqual(self.decidir(primeira["id"], "REJEITADO", motivo="Outro").status_code, 409)

        pdf_corrigido = gerar_pdf("PDF corrigido")
        reenvio = self.enviar(doc, ("corrigido.pdf", pdf_corrigido, "application/pdf"))
        self.assertEqual(reenvio.status_code, 201, reenvio.text)
        self.assertEqual(reenvio.json()["estado_documento"], "EM_ANALISE")
        segunda = reenvio.json()["versao"]
        pdf2 = f"/documentos/versoes/{segunda['id']}/pdf"
        self.assertEqual(self.consultar(pdf2, self.aprovador).content, pdf_corrigido)
        self.assertEqual(self.decidir(primeira["id"]).status_code, 409)
        self.sucesso(self.decidir(segunda["id"]), segunda["id"], "APROVADO", "APROVADO")
        self.assertEqual(self.decidir(segunda["id"]).status_code, 409)
        self.assertEqual(self.enviar(doc).status_code, 409)

        atual, historico = self.historico(doc)
        self.assertEqual((atual["numero_versao"], atual["estado"]), (2, "APROVADO"))
        self.assertEqual(atual["decisao"]["resultado"], "APROVADO")
        self.assertEqual(historico, anterior | {"atual": False})
        self.assertEqual([len(self.registros(v["id"])) for v in (atual, historico)], [1, 1])
        self.assertEqual(len(self.arquivos()), 3)  # Packing List e os dois PDFs da Invoice.
        self.assertEqual(self.consultar(pdf1).content, PDF)
        self.assertEqual(self.consultar(pdf2).content, pdf_corrigido)
        self.assertEqual(self.estado_do_pedido(), "APROVADO")

    def disputar_versao(self, outro_resultado):
        doc = self.preparar_pedido(INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        versao = self.historico(doc)[0]["id"]
        primeiro, segundo = self.disputar(
            partial(self.decidir, versao),
            partial(self.decidir, versao, outro_resultado, usuario=self.outro_aprovador, motivo="Divergência"),
        )
        self.assertEqual(sorted(r.status_code for r in (primeiro, segundo)), [201, 409])
        vencedor = primeiro if primeiro.status_code == 201 else segundo
        dados = vencedor.json()
        self.assertEqual(len(self.registros(versao)), 1)
        self.assertEqual(self.historico(doc)[0]["estado"], dados["estado_documento"])
        self.assertEqual(self.estado_do_pedido(), dados["estado_pedido"])

    def test_duas_aprovacoes_concorrentes(self):
        self.disputar_versao("APROVADO")

    def test_aprovacao_e_rejeicao_concorrentes(self):
        self.disputar_versao("REJEITADO")

    def test_decisoes_concorrentes_em_documentos_distintos(self):
        docs = self.preparar_pedido(INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.EM_ANALISE)
        versoes = [self.historico(doc)[0]["id"] for doc in docs.values()]
        respostas = self.disputar(*(partial(self.decidir, versao) for versao in versoes))
        self.assertEqual([r.status_code for r in respostas], [201, 201])
        self.assertCountEqual([r.json()["estado_pedido"] for r in respostas], ["EM_ANALISE", "APROVADO"])
        self.assertEqual([len(self.registros(v)) for v in versoes], [1, 1])
        self.assertEqual(self.estado_do_pedido(), "APROVADO")

    def test_rejeicao_e_reenvio_concorrentes(self):
        doc = self.preparar_pedido(INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        versao = self.historico(doc)[0]["id"]
        decisao, reenvio = self.disputar(
            partial(self.decidir, versao, "REJEITADO", motivo="Reenviar com correção"),
            partial(self.enviar, doc),
        )
        self.sucesso(decisao, versao, "REJEITADO", "REJEITADO", "Reenviar com correção")
        self.assertIn(reenvio.status_code, (201, 409))
        if reenvio.status_code == 201:
            atual, anterior = self.historico(doc)
            self.assertEqual(atual["estado"], "EM_ANALISE")
            self.assertIsNone(atual["decisao"])
            self.assertFalse(anterior["atual"])
            self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")
        else:
            anterior, = self.historico(doc)
            self.assertEqual(self.estado_do_pedido(), "REJEITADO")
        self.assertEqual(anterior["id"], versao)
        self.assertEqual(anterior["decisao"]["motivo"], "Reenviar com correção")
        self.assertEqual(len(self.registros(versao)), 1)

    def test_decisao_repetida_e_reenvio_concorrentes(self):
        doc = self.preparar_pedido(INVOICE=Estado.REJEITADO, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        anterior = self.historico(doc)[0]
        decisao, reenvio = self.disputar(partial(self.decidir, anterior["id"]), partial(self.enviar, doc))
        self.assertEqual(decisao.status_code, 409)
        self.assertEqual(reenvio.status_code, 201)
        self.assertEqual(self.historico(doc)[1], anterior | {"atual": False})
        self.assertEqual(len(self.registros(anterior["id"])), 1)
        self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")

    def test_rollback_da_decisao_se_atualizacao_do_pedido_falhar(self):
        doc = self.preparar_pedido(INVOICE=Estado.EM_ANALISE, PACKING_LIST=Estado.APROVADO)["INVOICE"]
        antes = self.historico(doc)
        versao = antes[0]["id"]
        arquivos = self.arquivos()

        def falhar_no_estado(conn, _cursor, statement, *args):
            if statement.startswith("UPDATE pedidos_compra"):
                conn.exec_driver_sql("SELECT 1/0")

        event.listen(engine, "before_cursor_execute", falhar_no_estado)
        try:
            with self.assertLogs("app.main"):
                resposta = self.decidir(versao)
                self.assertEqual(resposta.status_code, 500)
                self.assertEqual(resposta.json(), {"detail": "Falha interna"})
        finally:
            event.remove(engine, "before_cursor_execute", falhar_no_estado)

        self.assertEqual(self.registros(versao), [])
        self.assertEqual(self.historico(doc), antes)
        self.assertEqual(self.arquivos(), arquivos)
        self.assertEqual(self.estado_do_pedido(), "EM_ANALISE")
        self.sucesso(self.decidir(versao), versao, "APROVADO", "APROVADO")

    def test_banco_indisponivel_na_trava_retorna_503(self):
        doc = self.preparar_pedido(INVOICE=Estado.EM_ANALISE)["INVOICE"]
        versao = self.historico(doc)[0]["id"]
        erro = OperationalError(None, None, Exception("indisponível"))
        with patch("app.decisoes.bloquear_pedido", side_effect=erro), self.assertLogs("app.main"):
            resposta = self.decidir(versao)
        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.json(), {"detail": "PostgreSQL indisponível"})
        self.assertEqual(self.registros(versao), [])
