from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from app.auth import Atual, Banco
from app.authorization import (
    documento_acessivel, id_recurso, numeros_visiveis, pedidos_visiveis, recurso_nao_encontrado,
)
from app.consulta_schemas import (
    DecisaoResumo, DocumentoResumo, PedidoDetalhe, PedidoResumo, ProgressoObrigatorio,
    VersaoHistorico, VersaoResumo,
)
from app.domain import Estado, documentos_obrigatorios, estado_documento
from app.models import Decisao, Documento, PedidoCompra, TipoDocumento, VersaoDocumento


def sem_cache(response: Response) -> None:
    response.headers["Cache-Control"] = "private, no-store"


ERROS_LEITURA = {
    401: {"description": "Credencial ausente ou inválida"},
    503: {"description": "PostgreSQL indisponível"},
}
RECURSO_NAO_ENCONTRADO = {404: {"description": "Recurso não encontrado"}}

router = APIRouter(dependencies=[Depends(sem_cache)], responses=ERROS_LEITURA)

DADOS_PEDIDO = (joinedload(PedidoCompra.fornecedor), joinedload(PedidoCompra.pais_origem))
DADOS_VERSAO = (
    joinedload(VersaoDocumento.autor),
    joinedload(VersaoDocumento.decisao).joinedload(Decisao.aprovador),
)


def resumo_pedido(pedido: PedidoCompra) -> PedidoResumo:
    return PedidoResumo(
        n_pedido=pedido.n_pedido, fornecedor=pedido.fornecedor.nome,
        pais_origem=pedido.pais_origem.nome, modal=pedido.modal,
        data=pedido.data, estado=pedido.estado,
    )


def resumo_versao(versao: VersaoDocumento) -> VersaoResumo:
    return VersaoResumo(
        id=str(versao.id), numero_versao=versao.numero_versao,
        nome_arquivo=versao.nome_arquivo, tamanho_bytes=str(versao.tamanho_bytes),
        enviado_em=versao.enviado_em, autor=versao.autor.nome,
    )


def resumo_decisao(decisao: Decisao | None) -> DecisaoResumo | None:
    if decisao is None:
        return None
    return DecisaoResumo(
        resultado=decisao.resultado, motivo=decisao.motivo,
        aprovador=decisao.aprovador.nome, decidido_em=decisao.decidido_em,
    )


@router.get("/pedidos", tags=["Pedidos"])
def listar_pedidos(db: Banco, usuario: Atual) -> list[PedidoResumo]:
    consulta = pedidos_visiveis(usuario).options(*DADOS_PEDIDO).order_by(PedidoCompra.n_pedido)
    return [resumo_pedido(pedido) for pedido in db.scalars(consulta)]


@router.get("/pedidos/{n_pedido}", tags=["Pedidos"], responses=RECURSO_NAO_ENCONTRADO)
def detalhar_pedido(n_pedido: str, db: Banco, usuario: Atual) -> PedidoDetalhe:
    return detalhe_pedido(db, n_pedido, usuario)


def detalhe_pedido(db: Banco, n_pedido: str, usuario: Atual) -> PedidoDetalhe:
    ultima_versao = (
        select(func.max(VersaoDocumento.numero_versao))
        .where(VersaoDocumento.documento_id == Documento.id)
        .correlate(Documento)
        .scalar_subquery()
    )
    consulta = (
        pedidos_visiveis(usuario)
        .add_columns(Documento, TipoDocumento, VersaoDocumento)
        .outerjoin(PedidoCompra.documentos)
        .outerjoin(Documento.tipo)
        .outerjoin(Documento.versoes.and_(VersaoDocumento.numero_versao == ultima_versao))
        .options(*DADOS_PEDIDO, *DADOS_VERSAO)
        .where(PedidoCompra.n_pedido == n_pedido)
        .order_by(TipoDocumento.codigo)
        .execution_options(populate_existing=True)
    )
    linhas = db.execute(consulta).all()
    if not linhas:
        raise recurso_nao_encontrado()
    pedido = linhas[0][0]
    obrigatorios = documentos_obrigatorios(pedido.modal, pedido.pais_origem.america_do_sul)
    documentos = []
    for _, documento, tipo, versao in linhas:
        if documento is None:
            continue
        decisao = resumo_decisao(versao.decisao) if versao else None
        documentos.append(DocumentoResumo(
            id=str(documento.id), codigo=tipo.codigo, nome=tipo.nome,
            obrigatorio=tipo.codigo in obrigatorios,
            estado=estado_documento(versao is not None, decisao.resultado if decisao else None),
            versao_atual=resumo_versao(versao) if versao else None,
            decisao_atual=decisao,
        ))

    return PedidoDetalhe(
        **resumo_pedido(pedido).model_dump(),
        documentos=documentos,
        progresso_obrigatorio=ProgressoObrigatorio(
            total=len(obrigatorios),
            aprovados=sum(doc.obrigatorio and doc.estado == Estado.APROVADO for doc in documentos),
        ),
    )


@router.get("/documentos/{id}/versoes", tags=["Documentos"], responses=RECURSO_NAO_ENCONTRADO)
def listar_versoes(id: str, db: Banco, usuario: Atual) -> list[VersaoHistorico]:
    documento = documento_acessivel(db, usuario, id_recurso(id))
    consulta = (
        select(VersaoDocumento)
        .join(VersaoDocumento.documento)
        .where(VersaoDocumento.documento_id == documento.id, Documento.n_pedido.in_(numeros_visiveis(usuario)))
        .options(*DADOS_VERSAO)
        .order_by(VersaoDocumento.numero_versao.desc())
    )
    historico = []
    for indice, versao in enumerate(db.scalars(consulta)):
        decisao = resumo_decisao(versao.decisao)
        historico.append(VersaoHistorico(
            **resumo_versao(versao).model_dump(),
            atual=indice == 0,
            estado=estado_documento(True, decisao.resultado if decisao else None),
            decisao=decisao,
        ))
    return historico
