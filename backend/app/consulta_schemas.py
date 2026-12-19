from datetime import date, datetime

from pydantic import BaseModel

from app.domain import Estado, Modal, Resultado


class PedidoResumo(BaseModel):
    n_pedido: str
    fornecedor: str
    pais_origem: str
    modal: Modal
    data: date
    estado: Estado


class DecisaoResumo(BaseModel):
    resultado: Resultado
    motivo: str | None
    aprovador: str
    decidido_em: datetime


class VersaoResumo(BaseModel):
    id: str
    numero_versao: int
    nome_arquivo: str
    tamanho_bytes: str
    enviado_em: datetime
    autor: str


class VersaoHistorico(VersaoResumo):
    atual: bool
    estado: Estado
    decisao: DecisaoResumo | None


class DocumentoResumo(BaseModel):
    id: str
    codigo: str
    nome: str
    obrigatorio: bool
    estado: Estado
    versao_atual: VersaoResumo | None
    decisao_atual: DecisaoResumo | None


class ProgressoObrigatorio(BaseModel):
    total: int
    aprovados: int


class PedidoDetalhe(PedidoResumo):
    documentos: list[DocumentoResumo]
    progresso_obrigatorio: ProgressoObrigatorio


class EnvioCriado(BaseModel):
    versao: VersaoResumo
    estado_documento: Estado
    estado_pedido: Estado
