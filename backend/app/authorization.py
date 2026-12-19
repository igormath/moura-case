from fastapi import HTTPException
from sqlalchemy import Select, false, select

from app.auth import Atual, Banco, UsuarioAtual
from app.models import Decisao, Documento, PedidoCompra, VersaoDocumento
from app.security import Role, id_valido


def require_fornecedor(usuario: Atual) -> UsuarioAtual:
    if usuario.role is not Role.FORNECEDOR or usuario.fornecedor_id is None:
        raise HTTPException(403, "Operação não autorizada.")
    return usuario


def require_aprovador(usuario: Atual) -> UsuarioAtual:
    if usuario.role is not Role.APROVADOR:
        raise HTTPException(403, "Operação não autorizada.")
    return usuario


def pedidos_visiveis(usuario: UsuarioAtual) -> Select[tuple[PedidoCompra]]:
    consulta = select(PedidoCompra)
    if usuario.role is Role.APROVADOR:
        return consulta
    if usuario.role is Role.FORNECEDOR and usuario.fornecedor_id is not None:
        return consulta.where(PedidoCompra.fornecedor_id == usuario.fornecedor_id)
    return consulta.where(false())


def numeros_visiveis(usuario: UsuarioAtual) -> Select[tuple[str]]:
    return pedidos_visiveis(usuario).with_only_columns(PedidoCompra.n_pedido)


def recurso_nao_encontrado() -> HTTPException:
    return HTTPException(404, "Recurso não encontrado.", headers={"Cache-Control": "private, no-store"})


def id_recurso(valor: str) -> int:
    if not id_valido(valor):
        raise recurso_nao_encontrado()
    return int(valor)


def recurso_visivel[T](db: Banco, consulta: Select[tuple[T]]) -> T:
    recurso = db.scalars(consulta).one_or_none()
    if recurso is None:
        raise recurso_nao_encontrado()
    return recurso


def pedido_acessivel(db: Banco, usuario: Atual, n_pedido: str) -> PedidoCompra:
    return recurso_visivel(db, pedidos_visiveis(usuario).where(PedidoCompra.n_pedido == n_pedido))


def documento_acessivel(db: Banco, usuario: Atual, documento_id: int) -> Documento:
    return recurso_visivel(db, select(Documento).where(
        Documento.id == documento_id, Documento.n_pedido.in_(numeros_visiveis(usuario)),
    ))


def versao_acessivel(db: Banco, usuario: Atual, versao_id: int) -> VersaoDocumento:
    return recurso_visivel(db, select(VersaoDocumento).join(VersaoDocumento.documento).where(
        VersaoDocumento.id == versao_id, Documento.n_pedido.in_(numeros_visiveis(usuario)),
    ))


def decisao_acessivel(db: Banco, usuario: Atual, decisao_id: int) -> Decisao:
    return recurso_visivel(db, select(Decisao).join(Decisao.versao).join(VersaoDocumento.documento).where(
        Decisao.id == decisao_id, Documento.n_pedido.in_(numeros_visiveis(usuario)),
    ))
