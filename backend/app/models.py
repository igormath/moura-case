from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, Enum, ForeignKey, Identity,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.domain import Estado, Modal, Resultado


class Base(DeclarativeBase):
    pass


class Fornecedor(Base):
    __tablename__ = "fornecedores"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))

    usuarios: Mapped[list[UsuarioFornecedor]] = relationship(back_populates="fornecedor")
    pedidos: Mapped[list[PedidoCompra]] = relationship(back_populates="fornecedor")


class UsuarioFornecedor(Base):
    __tablename__ = "usuarios_fornecedor"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    fornecedor_id: Mapped[int] = mapped_column(ForeignKey("fornecedores.id"), index=True)
    nome: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(255), unique=True)

    fornecedor: Mapped[Fornecedor] = relationship(back_populates="usuarios")
    versoes: Mapped[list[VersaoDocumento]] = relationship(back_populates="autor")


class Aprovador(Base):
    __tablename__ = "aprovadores"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(255), unique=True)

    decisoes: Mapped[list[Decisao]] = relationship(back_populates="aprovador")


class PaisOrigem(Base):
    __tablename__ = "paises_origem"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    nome: Mapped[str] = mapped_column(String(100), unique=True)
    america_do_sul: Mapped[bool]

    pedidos: Mapped[list[PedidoCompra]] = relationship(back_populates="pais_origem")


class PedidoCompra(Base):
    __tablename__ = "pedidos_compra"

    n_pedido: Mapped[str] = mapped_column(String(20), primary_key=True)
    fornecedor_id: Mapped[int] = mapped_column(ForeignKey("fornecedores.id"), index=True)
    pais_origem_id: Mapped[int] = mapped_column(ForeignKey("paises_origem.id"), index=True)
    modal: Mapped[Modal] = mapped_column(Enum(Modal, name="modal_transporte"))
    estado: Mapped[Estado] = mapped_column(
        Enum(Estado, name="estado_pedido"), server_default=Estado.PENDENTE
    )
    data: Mapped[date]

    fornecedor: Mapped[Fornecedor] = relationship(back_populates="pedidos")
    pais_origem: Mapped[PaisOrigem] = relationship(back_populates="pedidos")
    documentos: Mapped[list[Documento]] = relationship(back_populates="pedido")


class TipoDocumento(Base):
    __tablename__ = "tipos_documento"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nome: Mapped[str] = mapped_column(String(100))

    documentos: Mapped[list[Documento]] = relationship(back_populates="tipo")


class Documento(Base):
    __tablename__ = "documentos"
    __table_args__ = (
        UniqueConstraint("n_pedido", "tipo_documento_id", name="uq_documentos_pedido_tipo"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    n_pedido: Mapped[str] = mapped_column(ForeignKey("pedidos_compra.n_pedido"))
    tipo_documento_id: Mapped[int] = mapped_column(ForeignKey("tipos_documento.id"), index=True)

    pedido: Mapped[PedidoCompra] = relationship(back_populates="documentos")
    tipo: Mapped[TipoDocumento] = relationship(back_populates="documentos")
    versoes: Mapped[list[VersaoDocumento]] = relationship(
        back_populates="documento", order_by="VersaoDocumento.numero_versao"
    )


class VersaoDocumento(Base):
    __tablename__ = "versoes_documento"
    __table_args__ = (
        UniqueConstraint("documento_id", "numero_versao", name="uq_versoes_documento_numero"),
        CheckConstraint("numero_versao > 0", name="ck_versoes_numero_positivo"),
        CheckConstraint("tamanho_bytes > 0", name="ck_versoes_tamanho_positivo"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    documento_id: Mapped[int] = mapped_column(ForeignKey("documentos.id"))
    numero_versao: Mapped[int]
    nome_arquivo: Mapped[str] = mapped_column(String(255))
    caminho_arquivo: Mapped[str] = mapped_column(String(500), unique=True)
    tamanho_bytes: Mapped[int] = mapped_column(BigInteger)
    enviado_por: Mapped[int] = mapped_column(ForeignKey("usuarios_fornecedor.id"), index=True)
    enviado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    documento: Mapped[Documento] = relationship(back_populates="versoes")
    autor: Mapped[UsuarioFornecedor] = relationship(back_populates="versoes")
    decisao: Mapped[Decisao | None] = relationship(back_populates="versao")


class Decisao(Base):
    __tablename__ = "decisoes"
    __table_args__ = (
        CheckConstraint(
            "resultado <> 'REJEITADO' OR (motivo IS NOT NULL AND motivo ~ '[^[:space:]]')",
            name="ck_decisoes_motivo_rejeicao",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    versao_documento_id: Mapped[int] = mapped_column(ForeignKey("versoes_documento.id"), unique=True)
    aprovador_id: Mapped[int] = mapped_column(ForeignKey("aprovadores.id"), index=True)
    resultado: Mapped[Resultado] = mapped_column(Enum(Resultado, name="resultado_decisao"))
    motivo: Mapped[str | None] = mapped_column(Text)
    decidido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    versao: Mapped[VersaoDocumento] = relationship(back_populates="decisao")
    aprovador: Mapped[Aprovador] = relationship(back_populates="decisoes")
