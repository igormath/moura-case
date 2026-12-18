"""Create initial domain tables and seed bookkeeping."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261217_01"
down_revision = None
branch_labels = None
depends_on = None

modal = postgresql.ENUM("MARITIMO", "AEREO", "RODOVIARIO", name="modal_transporte", create_type=False)
estado = postgresql.ENUM(
    "PENDENTE", "EM_ANALISE", "APROVADO", "REJEITADO", name="estado_pedido", create_type=False
)
resultado = postgresql.ENUM("APROVADO", "REJEITADO", name="resultado_decisao", create_type=False)


def upgrade() -> None:
    for enum in (modal, estado, resultado):
        enum.create(op.get_bind(), checkfirst=False)

    op.create_table(
        "fornecedores",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("nome", sa.String(150), nullable=False),
    )
    op.create_table(
        "usuarios_fornecedor",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("fornecedor_id", sa.BigInteger(), sa.ForeignKey("fornecedores.id"), nullable=False),
        sa.Column("nome", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
    )
    op.create_table(
        "aprovadores",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("nome", sa.String(150), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
    )
    op.create_table(
        "paises_origem",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("nome", sa.String(100), nullable=False, unique=True),
        sa.Column("america_do_sul", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "pedidos_compra",
        sa.Column("n_pedido", sa.String(20), primary_key=True),
        sa.Column("fornecedor_id", sa.BigInteger(), sa.ForeignKey("fornecedores.id"), nullable=False),
        sa.Column("pais_origem_id", sa.BigInteger(), sa.ForeignKey("paises_origem.id"), nullable=False),
        sa.Column("modal", modal, nullable=False),
        sa.Column("estado", estado, nullable=False, server_default="PENDENTE"),
        sa.Column("data", sa.Date(), nullable=False),
    )
    op.create_table(
        "tipos_documento",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("codigo", sa.String(20), nullable=False, unique=True),
        sa.Column("nome", sa.String(100), nullable=False),
    )
    op.create_table(
        "documentos",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("n_pedido", sa.String(20), sa.ForeignKey("pedidos_compra.n_pedido"), nullable=False),
        sa.Column("tipo_documento_id", sa.BigInteger(), sa.ForeignKey("tipos_documento.id"), nullable=False),
        sa.UniqueConstraint("n_pedido", "tipo_documento_id", name="uq_documentos_pedido_tipo"),
    )
    op.create_table(
        "versoes_documento",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("documento_id", sa.BigInteger(), sa.ForeignKey("documentos.id"), nullable=False),
        sa.Column("numero_versao", sa.Integer(), nullable=False),
        sa.Column("nome_arquivo", sa.String(255), nullable=False),
        sa.Column("caminho_arquivo", sa.String(500), nullable=False, unique=True),
        sa.Column("tamanho_bytes", sa.BigInteger(), nullable=False),
        sa.Column("enviado_por", sa.BigInteger(), sa.ForeignKey("usuarios_fornecedor.id"), nullable=False),
        sa.Column("enviado_em", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("documento_id", "numero_versao", name="uq_versoes_documento_numero"),
        sa.CheckConstraint("numero_versao > 0", name="ck_versoes_numero_positivo"),
        sa.CheckConstraint("tamanho_bytes > 0", name="ck_versoes_tamanho_positivo"),
    )
    op.create_table(
        "decisoes",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "versao_documento_id", sa.BigInteger(), sa.ForeignKey("versoes_documento.id"),
            nullable=False, unique=True,
        ),
        sa.Column("aprovador_id", sa.BigInteger(), sa.ForeignKey("aprovadores.id"), nullable=False),
        sa.Column("resultado", resultado, nullable=False),
        sa.Column("motivo", sa.Text()),
        sa.Column("decidido_em", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resultado <> 'REJEITADO' OR (motivo IS NOT NULL AND motivo ~ '[^[:space:]]')",
            name="ck_decisoes_motivo_rejeicao",
        ),
    )
    op.create_index("ix_usuarios_fornecedor_fornecedor_id", "usuarios_fornecedor", ["fornecedor_id"])
    op.create_index("ix_pedidos_compra_fornecedor_id", "pedidos_compra", ["fornecedor_id"])
    op.create_index("ix_pedidos_compra_pais_origem_id", "pedidos_compra", ["pais_origem_id"])
    op.create_index("ix_documentos_tipo_documento_id", "documentos", ["tipo_documento_id"])
    op.create_index("ix_versoes_documento_enviado_por", "versoes_documento", ["enviado_por"])
    op.create_index("ix_decisoes_aprovador_id", "decisoes", ["aprovador_id"])

    op.create_table("cargas_iniciais", sa.Column("codigo", sa.String(50), primary_key=True))


def downgrade() -> None:
    for table in (
        "cargas_iniciais", "decisoes", "versoes_documento", "documentos", "tipos_documento",
        "pedidos_compra", "paises_origem", "aprovadores", "usuarios_fornecedor", "fornecedores",
    ):
        op.drop_table(table)

    for enum in (resultado, estado, modal):
        enum.drop(op.get_bind(), checkfirst=False)
