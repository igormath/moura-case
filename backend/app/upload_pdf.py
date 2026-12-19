import os
import re
from collections.abc import AsyncIterator
from unicodedata import category

from fastapi import HTTPException, Request
from pypdf import PdfReader
from python_multipart.exceptions import MultipartParseError
from python_multipart.multipart import parse_options_header
from starlette.datastructures import FormData, UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser

SOBRECARGA_MULTIPART = 64 * 1024


def limite_upload() -> int:
    valor = os.environ.get("MAX_UPLOAD_SIZE_BYTES", "10485760")
    if not re.fullmatch(r"[0-9]{1,16}", valor) or not 0 < int(valor) <= 2**53 - 1 - SOBRECARGA_MULTIPART:
        raise ValueError("MAX_UPLOAD_SIZE_BYTES deve ser um inteiro positivo dentro do limite suportado.")
    return int(valor)


class CorpoExcedido(MultiPartException):
    pass


async def corpo_limitado(request: Request, limite: int) -> AsyncIterator[bytes]:
    recebido = 0
    async for bloco in request.stream():
        recebido += len(bloco)
        if recebido > limite:
            raise CorpoExcedido("Limite do corpo excedido.")
        yield bloco


class FormularioUpload(MultiPartParser):
    completo = False

    def on_end(self) -> None:
        self.completo = True
        super().on_end()

    async def parse(self) -> FormData:
        formulario = await super().parse()
        if not self.completo:
            # Uma parte truncada pode ter aberto um arquivo sem adicioná-lo ao FormData.
            for arquivo in self._files_to_close_on_error:
                arquivo.close()
            raise MultiPartException("Formulário incompleto.")
        return formulario


async def receber_formulario(request: Request, limite: int) -> FormData:
    tipo, _ = parse_options_header(request.headers.get("content-type"))
    if tipo != b"multipart/form-data":
        raise HTTPException(415, "Envie o PDF em um formulário multipart.")
    parser = FormularioUpload(
        request.headers, corpo_limitado(request, limite + SOBRECARGA_MULTIPART),
        max_files=1, max_fields=0,
    )
    try:
        return await parser.parse()
    except CorpoExcedido:
        raise HTTPException(413, "O envio excede o limite de tamanho.") from None
    except (MultiPartException, MultipartParseError):
        raise HTTPException(422, "Envie exatamente um arquivo no campo arquivo.") from None


def validar_pdf(formulario: FormData, limite: int) -> tuple[UploadFile, str, int]:
    arquivo = formulario.get("arquivo")
    if not isinstance(arquivo, UploadFile) or len(formulario.multi_items()) != 1:
        raise HTTPException(422, "Envie exatamente um arquivo no campo arquivo.")

    nome = (arquivo.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    nome = "".join(caractere for caractere in nome if category(caractere) not in {"Cc", "Cf"}).strip()
    if not 4 < len(nome) <= 255:
        raise HTTPException(422, "Use um nome de arquivo válido de até 255 caracteres.")
    tipo, _ = parse_options_header(arquivo.content_type)
    if not nome.lower().endswith(".pdf") or tipo != b"application/pdf":
        raise HTTPException(415, "Selecione um arquivo com extensão .pdf e tipo application/pdf.")

    tamanho = arquivo.size or 0
    if tamanho > limite:
        raise HTTPException(413, "O PDF excede o limite de tamanho.")
    if not tamanho:
        raise HTTPException(422, "O arquivo está vazio.")
    if not re.match(rb"%PDF-[0-9]\.[0-9](?:[\r\n \t]|$)", arquivo.file.read(9)):
        raise HTTPException(422, "O conteúdo não tem uma assinatura PDF válida.")

    arquivo.file.seek(0)
    try:
        leitor = PdfReader(arquivo.file, strict=True)
        if leitor.is_encrypted and not leitor.decrypt(""):
            raise HTTPException(422, "O PDF exige uma senha para leitura.")
        # Acessar a primeira página também verifica sua resolução na árvore do PDF.
        leitor.pages[0]
    except (HTTPException, OSError):
        raise
    except Exception:
        # PDFs malformados podem gerar erros de estrutura ou de tipos internos no parser.
        raise HTTPException(422, "O PDF está corrompido, sem páginas ou não pode ser lido.") from None
    arquivo.file.seek(0)
    return arquivo, nome, tamanho
