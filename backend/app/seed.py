import logging
import os
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import engine
from app.domain import Estado, Modal, Resultado, estado_documento, estado_pedido
from app.models import (
    Aprovador, Decisao, Documento, Fornecedor, PaisOrigem, PedidoCompra,
    TipoDocumento, UsuarioFornecedor, VersaoDocumento,
)
from app.seed_metadata import cargas_iniciais
from app.seed_pdf import gerar_pdf, gravar_pdf

logger = logging.getLogger(__name__)
CARGA = "demonstracao-fase-2"
DATA_PEDIDO = date(2026, 11, 10)
PRIMEIRO_ENVIO = datetime(2026, 11, 11, 12, tzinfo=UTC)
PAISES_SUL_AMERICANOS = (
    "Argentina", "Bolívia", "Brasil", "Chile", "Colômbia", "Equador",
    "Guiana", "Paraguai", "Peru", "Suriname", "Uruguai", "Venezuela",
)
TIPOS = {
    "INVOICE": "Invoice (fatura comercial)",
    "PACKING_LIST": "Packing List (lista de volumes)",
    "BL": "Bill of Lading",
    "AWB": "Air Waybill",
    "CO": "Certificado de Origem",
}
A = Resultado.APROVADO
R = Resultado.REJEITADO

# As decisões de cada documento aparecem em ordem de versão.
CENARIOS = (
    ("4500012589", Modal.MARITIMO, "Argentina", Estado.APROVADO, {
        "INVOICE": (R, A), "PACKING_LIST": (A,), "BL": (A,), "CO": (A,), "AWB": (R,),
    }),
    ("4500012590", Modal.MARITIMO, "Estados Unidos", Estado.REJEITADO, {
        "INVOICE": (R,), "BL": (None,),
    }),
    ("4500012591", Modal.AEREO, "Argentina", Estado.EM_ANALISE, {
        "INVOICE": (A,), "PACKING_LIST": (A,), "AWB": (R, None), "CO": (A,),
    }),
    ("4500012592", Modal.AEREO, "Estados Unidos", Estado.PENDENTE, {
        "AWB": (None,),
    }),
    ("4500012593", Modal.RODOVIARIO, "Argentina", Estado.APROVADO, {
        "INVOICE": (A,), "PACKING_LIST": (A,), "CO": (A,),
    }),
    ("4500012594", Modal.RODOVIARIO, "Estados Unidos", Estado.PENDENTE, {}),
)


def preparar_dados(session: Session) -> dict[Path, bytes]:
    paises = {
        nome: PaisOrigem(nome=nome, america_do_sul=nome in PAISES_SUL_AMERICANOS)
        for nome in (*PAISES_SUL_AMERICANOS, "Estados Unidos")
    }
    tipos = {codigo: TipoDocumento(codigo=codigo, nome=nome) for codigo, nome in TIPOS.items()}
    session.add_all([*paises.values(), *tipos.values()])
    autores = (
        UsuarioFornecedor(
            nome="Ana Exemplo", email="ana@example.com",
            fornecedor=Fornecedor(nome="Fornecedor Exemplo Ltd."),
        ),
        UsuarioFornecedor(
            nome="Bruno Exemplo", email="bruno@example.com",
            fornecedor=Fornecedor(nome="Transporte Exemplo Ltd."),
        ),
    )
    aprovadores = (
        Aprovador(nome="Carla Exemplo", email="carla@example.com"),
        Aprovador(nome="Diego Exemplo", email="diego@example.com"),
    )
    arquivos = {}
    for indice, (numero, modal, pais, esperado, historicos) in enumerate(CENARIOS):
        autor = autores[indice % len(autores)]
        aprovador = aprovadores[indice % len(aprovadores)]
        pedido = PedidoCompra(
            n_pedido=numero, fornecedor=autor.fornecedor, pais_origem=paises[pais],
            modal=modal, data=DATA_PEDIDO,
        )
        session.add(pedido)
        estados = {}
        for codigo, tipo in tipos.items():
            documento = Documento(pedido=pedido, tipo=tipo)
            session.add(documento)
            historico = historicos.get(codigo, ())
            for versao, resultado in enumerate(historico, start=1):
                relativo = Path(numero) / codigo.lower() / f"v{versao}.pdf"
                pdf = gerar_pdf(f"Documento ficticio - {numero} - {codigo} - Versao {versao}")
                arquivos[relativo] = pdf
                enviado_em = PRIMEIRO_ENVIO + timedelta(days=versao - 1)
                envio = VersaoDocumento(
                    documento=documento, autor=autor, numero_versao=versao,
                    nome_arquivo=f"{codigo.lower()}_v{versao}.pdf",
                    caminho_arquivo=relativo.as_posix(), tamanho_bytes=len(pdf),
                    enviado_em=enviado_em,
                )
                session.add(envio)
                if resultado is not None:
                    session.add(Decisao(
                        versao=envio, aprovador=aprovador, resultado=resultado,
                        motivo="Dados divergentes no documento fictício." if resultado == R else None,
                        decidido_em=enviado_em + timedelta(hours=1),
                    ))
            estados[codigo] = estado_documento(bool(historico), historico[-1] if historico else None)
        pedido.estado = estado_pedido(modal, pedido.pais_origem.america_do_sul, estados)
        if pedido.estado != esperado:
            raise RuntimeError(f"Estado inesperado no cenário do pedido {numero}: {pedido.estado}")
    return arquivos


def executar_seed() -> None:
    raiz = Path(os.environ["UPLOAD_DIR"]).resolve()
    criados: list[Path] = []
    with Session(engine) as session:
        try:
            # A PK serializa chamadas concorrentes e só confirma a carga junto dos dados.
            registro = session.execute(
                insert(cargas_iniciais).values(codigo=CARGA)
                .on_conflict_do_nothing().returning(cargas_iniciais.c.codigo)
            ).scalar_one_or_none()
            if registro is None:
                logger.info("Carga de demonstração já aplicada.")
                return

            arquivos = preparar_dados(session)
            session.flush()
            for relativo, conteudo in arquivos.items():
                gravar_pdf(raiz, relativo, conteudo, criados)
        except Exception:
            # Remover os arquivos antes de liberar a trava para outra tentativa.
            for caminho in criados:
                try:
                    caminho.unlink()
                except OSError:
                    logger.exception("Falha ao compensar a gravação de %s", caminho)
            raise

        # Em caso de commit incerto, os PDFs ficam disponíveis para reconciliação.
        session.commit()
        logger.info("Carga de demonstração aplicada com %d PDFs.", len(arquivos))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    executar_seed()
