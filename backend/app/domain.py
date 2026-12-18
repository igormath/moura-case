from collections.abc import Mapping
from enum import StrEnum


class Modal(StrEnum):
    MARITIMO = "MARITIMO"
    AEREO = "AEREO"
    RODOVIARIO = "RODOVIARIO"


class Estado(StrEnum):
    PENDENTE = "PENDENTE"
    EM_ANALISE = "EM_ANALISE"
    APROVADO = "APROVADO"
    REJEITADO = "REJEITADO"


class Resultado(StrEnum):
    APROVADO = "APROVADO"
    REJEITADO = "REJEITADO"


def documentos_obrigatorios(modal: Modal, america_do_sul: bool) -> set[str]:
    codigos = {"INVOICE", "PACKING_LIST"}
    if modal == Modal.MARITIMO:
        codigos.add("BL")
    if modal == Modal.AEREO:
        codigos.add("AWB")
    if america_do_sul:
        codigos.add("CO")
    return codigos


def estado_documento(tem_versao: bool, resultado: Resultado | None) -> Estado:
    if not tem_versao:
        return Estado.PENDENTE
    if resultado is None:
        return Estado.EM_ANALISE
    return Estado(resultado)


def estado_pedido(
    modal: Modal, america_do_sul: bool, estados: Mapping[str, Estado]
) -> Estado:
    obrigatorios = {
        estados.get(codigo, Estado.PENDENTE)
        for codigo in documentos_obrigatorios(modal, america_do_sul)
    }
    for estado in (Estado.REJEITADO, Estado.PENDENTE, Estado.EM_ANALISE):
        if estado in obrigatorios:
            return estado
    return Estado.APROVADO
