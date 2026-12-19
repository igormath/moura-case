from datetime import UTC, datetime
from typing import Annotated, Self

from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.auth import Banco, UsuarioAtual, consultar_usuario, credencial_invalida
from app.authorization import (
    id_recurso, numeros_visiveis, recurso_nao_encontrado, require_aprovador,
)
from app.consulta_schemas import DecisaoResumo
from app.consultas import ERROS_LEITURA, RECURSO_NAO_ENCONTRADO, detalhe_pedido, sem_cache
from app.domain import Estado, Resultado
from app.escritas import atualizar_estado_pedido, bloquear_pedido
from app.models import Decisao, Documento, VersaoDocumento

router = APIRouter(tags=["Documentos"], dependencies=[Depends(sem_cache)], responses=ERROS_LEITURA)
AprovadorAtual = Annotated[UsuarioAtual, Depends(require_aprovador)]


class NovaDecisao(BaseModel):
    model_config = ConfigDict(extra="forbid")

    resultado: Resultado
    motivo: str | None = None

    @field_validator("motivo")
    @classmethod
    def normalizar_motivo(cls, motivo: str | None) -> str | None:
        if motivo is None:
            return None
        if "\x00" in motivo:
            raise ValueError("O motivo contém um caractere inválido.")
        return motivo.strip() or None

    @model_validator(mode="after")
    def exigir_motivo_de_rejeicao(self) -> Self:
        if self.resultado == Resultado.REJEITADO and self.motivo is None:
            raise ValueError("Informe o motivo da rejeição.")
        return self


class DecisaoRegistrada(DecisaoResumo):
    id: str
    versao_documento_id: str
    aprovador_id: str


class DecisaoCriada(BaseModel):
    decisao: DecisaoRegistrada
    estado_documento: Estado
    estado_pedido: Estado


def conflito_decisao() -> HTTPException:
    return HTTPException(409, "Somente a versão atual em análise pode receber uma decisão.")


@router.post(
    "/documentos/versoes/{id}/decisao", status_code=201,
    responses={
        **RECURSO_NAO_ENCONTRADO,
        403: {"description": "Operação exclusiva de aprovador"},
        409: {"description": "Versão histórica ou estado incompatível"},
        500: {"description": "Falha interna"},
    },
)
def criar_decisao(id: str, dados: NovaDecisao, db: Banco, usuario: AprovadorAtual) -> DecisaoCriada:
    versao_id = id_recurso(id)
    vinculo = db.execute(
        select(Documento.id, Documento.n_pedido)
        .join(VersaoDocumento.documento)
        .where(VersaoDocumento.id == versao_id, Documento.n_pedido.in_(numeros_visiveis(usuario)))
    ).one_or_none()
    if vinculo is None:
        raise recurso_nao_encontrado()
    documento_id, n_pedido = vinculo
    # Apenas identificadores atravessam a fronteira entre as duas transações.
    db.rollback()

    try:
        with db.begin():
            pedido = bloquear_pedido(db, usuario, n_pedido, documento_id)
            identidade = consultar_usuario(db, usuario.categoria, usuario.id)
            if identidade is None:
                raise credencial_invalida()
            aprovador = require_aprovador(identidade)

            if db.get(VersaoDocumento, versao_id) is None:
                raise recurso_nao_encontrado()
            detalhe = detalhe_pedido(db, pedido.n_pedido, aprovador)
            atual = next(doc for doc in detalhe.documentos if doc.id == str(documento_id))
            if atual.versao_atual is None or atual.versao_atual.id != str(versao_id):
                raise conflito_decisao()
            if atual.estado != Estado.EM_ANALISE or atual.decisao_atual is not None:
                raise conflito_decisao()

            decisao = Decisao(
                versao_documento_id=versao_id, aprovador_id=aprovador.id,
                resultado=dados.resultado, motivo=dados.motivo, decidido_em=datetime.now(UTC),
            )
            db.add(decisao)
            db.flush()
            atualizado = detalhe_pedido(db, pedido.n_pedido, aprovador)
            documento = next(doc for doc in atualizado.documentos if doc.id == str(documento_id))
            atualizar_estado_pedido(pedido, atualizado)
            resposta = DecisaoCriada(
                decisao=DecisaoRegistrada(
                    id=str(decisao.id), versao_documento_id=str(versao_id), aprovador_id=str(aprovador.id),
                    resultado=decisao.resultado, motivo=decisao.motivo, aprovador=aprovador.nome,
                    decidido_em=decisao.decidido_em,
                ),
                estado_documento=documento.estado, estado_pedido=pedido.estado,
            )
    except IntegrityError as erro:
        if isinstance(erro.orig, UniqueViolation) and (
            erro.orig.diag.constraint_name == "decisoes_versao_documento_id_key"
        ):
            raise conflito_decisao() from None
        raise
    return resposta
