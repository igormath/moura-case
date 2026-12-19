import logging
import os
import stat
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.auth import Atual, Banco
from app.authorization import id_recurso, versao_acessivel
from app.consultas import ERROS_LEITURA, RECURSO_NAO_ENCONTRADO

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Documentos"], responses=ERROS_LEITURA)
CABECALHOS_PRIVADOS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


@router.get(
    "/documentos/versoes/{id}/pdf",
    response_class=FileResponse,
    responses={
        **RECURSO_NAO_ENCONTRADO,
        200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}},
        206: {"description": "Conteúdo parcial do PDF"},
        416: {"description": "Intervalo fora do arquivo"},
        500: {"description": "PDF indisponível no armazenamento"},
    },
)
def visualizar_pdf(id: str, db: Banco, usuario: Atual) -> FileResponse:
    versao = versao_acessivel(db, usuario, id_recurso(id))
    try:
        raiz = Path(os.environ["UPLOAD_DIR"]).resolve(strict=True)
        relativo = Path(versao.caminho_arquivo)
        if relativo.is_absolute() or ".." in relativo.parts:
            raise ValueError("Caminho relativo inválido")
        caminho = (raiz / relativo).resolve(strict=True)
        if not caminho.is_relative_to(raiz):
            raise ValueError("Caminho fora da raiz")
        metadados = caminho.stat()
        if not stat.S_ISREG(metadados.st_mode):
            raise ValueError("Arquivo não regular")
    except (KeyError, OSError, RuntimeError, ValueError) as erro:
        logger.error("PDF indisponível para a versão %s (%s).", versao.id, type(erro).__name__)
        raise HTTPException(500, "PDF indisponível.", headers=CABECALHOS_PRIVADOS) from None

    nome = quote(versao.nome_arquivo, safe="")
    return FileResponse(
        caminho, stat_result=metadados, media_type="application/pdf",
        headers={
            **CABECALHOS_PRIVADOS,
            "Content-Disposition": f"inline; filename*=UTF-8''{nome}",
        },
    )
