import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfileobj
from typing import Annotated, BinaryIO
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from app.auth import Banco, UsuarioAtual, consultar_usuario, credencial_invalida
from app.authorization import (
    documento_acessivel, id_recurso, pedidos_visiveis, recurso_nao_encontrado,
    recurso_visivel, require_fornecedor,
)
from app.consulta_schemas import EnvioCriado
from app.consultas import ERROS_LEITURA, RECURSO_NAO_ENCONTRADO, detalhe_pedido, sem_cache
from app.domain import Estado, estado_pedido
from app.models import Documento, PedidoCompra, VersaoDocumento
from app.upload_pdf import limite_upload, receber_formulario, validar_pdf

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Documentos"], dependencies=[Depends(sem_cache)], responses=ERROS_LEITURA)
FornecedorAtual = Annotated[UsuarioAtual, Depends(require_fornecedor)]


def remover_arquivo(caminho: Path) -> None:
    try:
        caminho.unlink(missing_ok=True)
    except OSError as erro:
        logger.error("Falha na compensação do upload %s (%s).", caminho.name, type(erro).__name__)


def gravar_arquivo(relativo: Path, origem: BinaryIO) -> Path:
    raiz = Path(os.environ["UPLOAD_DIR"]).resolve()
    destino = raiz / relativo
    if relativo.is_absolute() or ".." in relativo.parts or not destino.resolve().is_relative_to(raiz):
        raise ValueError("Caminho de upload inválido.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    # Uma colisão falha antes de a tentativa adquirir a propriedade do caminho.
    arquivo = destino.open("xb")
    try:
        with arquivo:
            copyfileobj(origem, arquivo, length=64 * 1024)
            arquivo.flush()
            os.fsync(arquivo.fileno())
    except BaseException:
        remover_arquivo(destino)
        raise
    return destino


def criar_versao(
    db: Session, usuario: UsuarioAtual, n_pedido: str, documento_id: int,
    origem: BinaryIO, nome: str, tamanho: int,
) -> EnvioCriado:
    gravado = None
    try:
        # A consulta inicial terminou antes do recebimento. Esta transação começa pela trava.
        pedido = recurso_visivel(db, pedidos_visiveis(usuario).where(
            PedidoCompra.n_pedido == n_pedido,
            select(Documento.id).where(
                Documento.id == documento_id, Documento.n_pedido == PedidoCompra.n_pedido,
            ).exists(),
        ).with_for_update(of=PedidoCompra).execution_options(populate_existing=True))

        usuario = consultar_usuario(db, usuario.categoria, usuario.id)
        if usuario is None:
            raise credencial_invalida()
        documento = documento_acessivel(db, usuario, documento_id)
        if documento.n_pedido != pedido.n_pedido:
            raise recurso_nao_encontrado()

        detalhe = detalhe_pedido(db, pedido, usuario)
        atual = next(doc for doc in detalhe.documentos if doc.id == str(documento_id))
        if atual.estado not in (Estado.PENDENTE, Estado.REJEITADO):
            raise HTTPException(409, "O estado atual do documento não permite um novo envio.")
        numero = atual.versao_atual.numero_versao + 1 if atual.versao_atual else 1
        relativo = Path(n_pedido) / atual.codigo.lower() / f"v{numero}-{uuid4()}.pdf"
        gravado = gravar_arquivo(relativo, origem)

        versao = VersaoDocumento(
            documento_id=documento_id, enviado_por=usuario.id, numero_versao=numero,
            nome_arquivo=nome, caminho_arquivo=relativo.as_posix(), tamanho_bytes=tamanho,
            enviado_em=datetime.now(UTC),
        )
        db.add(versao)
        db.flush()
        atualizado = detalhe_pedido(db, pedido, usuario)
        enviado = next(doc for doc in atualizado.documentos if doc.id == str(documento_id))
        pedido.estado = estado_pedido(
            pedido.modal, pedido.pais_origem.america_do_sul,
            {doc.codigo: doc.estado for doc in atualizado.documentos},
        )
        resposta = EnvioCriado(
            versao=enviado.versao_atual, estado_documento=enviado.estado, estado_pedido=pedido.estado,
        )
        # Conclui a escrita SQL antes de entrar na zona de resultado de commit incerto.
        db.flush()
    except BaseException:
        try:
            db.rollback()
        finally:
            if gravado is not None:
                remover_arquivo(gravado)
        raise

    try:
        db.commit()
    except Exception as erro:
        logger.error("Resultado do commit do upload %s não confirmado (%s).",
                     gravado.name, type(erro).__name__)
        raise
    return resposta


@router.post(
    "/documentos/{id}/versoes", status_code=201,
    responses={
        **RECURSO_NAO_ENCONTRADO,
        403: {"description": "Operação exclusiva de fornecedor"},
        409: {"description": "Estado incompatível com novo envio"},
        413: {"description": "Limite de tamanho excedido"},
        415: {"description": "Tipo de arquivo incompatível"},
        422: {"description": "Formulário ou conteúdo PDF inválido"},
        500: {"description": "Falha interna"},
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object", "required": ["arquivo"], "additionalProperties": False,
                        "properties": {"arquivo": {"type": "string", "format": "binary"}},
                    },
                },
            },
        },
    },
)
async def enviar_pdf(id: str, request: Request, db: Banco, usuario: FornecedorAtual) -> EnvioCriado:
    documento_id = id_recurso(id)

    def consultar_pedido() -> str:
        numero = documento_acessivel(db, usuario, documento_id).n_pedido
        db.rollback()
        return numero

    n_pedido = await run_in_threadpool(consultar_pedido)
    try:
        limite = limite_upload()
        formulario = await receber_formulario(request, limite)
        try:
            arquivo, nome, tamanho = await run_in_threadpool(validar_pdf, formulario, limite)
            return await run_in_threadpool(
                criar_versao, db, usuario, n_pedido, documento_id, arquivo.file, nome, tamanho,
            )
        finally:
            await formulario.close()
    except ClientDisconnect:
        raise HTTPException(422, "Envio interrompido.") from None
    except (KeyError, OSError, RuntimeError, ValueError) as erro:
        logger.error("Falha operacional no upload do documento %s (%s).",
                     documento_id, type(erro).__name__)
        raise HTTPException(500, "Falha ao armazenar o PDF.") from None
