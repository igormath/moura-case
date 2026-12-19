from sqlalchemy import select

from app.auth import Banco, UsuarioAtual
from app.authorization import pedidos_visiveis, recurso_visivel
from app.consulta_schemas import PedidoDetalhe
from app.domain import estado_pedido
from app.models import Documento, PedidoCompra


def bloquear_pedido(db: Banco, usuario: UsuarioAtual, n_pedido: str, documento_id: int) -> PedidoCompra:
    return recurso_visivel(db, pedidos_visiveis(usuario).where(
        PedidoCompra.n_pedido == n_pedido,
        select(Documento.id).where(
            Documento.id == documento_id, Documento.n_pedido == PedidoCompra.n_pedido,
        ).exists(),
    ).with_for_update(of=PedidoCompra).execution_options(populate_existing=True))


def atualizar_estado_pedido(pedido: PedidoCompra, detalhe: PedidoDetalhe) -> None:
    pedido.estado = estado_pedido(
        pedido.modal, pedido.pais_origem.america_do_sul,
        {doc.codigo: doc.estado for doc in detalhe.documentos},
    )
