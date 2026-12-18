import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def gerar_pdf(rotulo: str) -> bytes:
    texto = f"BT /F1 14 Tf 40 780 Td ({rotulo}) Tj ET".encode("ascii")
    objetos = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(texto)} >>\nstream\n".encode() + texto + b"\nendstream",
    )
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(pdf))
        pdf.extend(f"{numero} 0 obj\n".encode() + objeto + b"\nendobj\n")

    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objetos) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(
        f"trailer\n<< /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(pdf)


def gravar_pdf(raiz: Path, relativo: Path, conteudo: bytes, criados: list[Path]) -> None:
    destino = raiz / relativo
    if not destino.resolve().is_relative_to(raiz) or destino.is_symlink():
        raise RuntimeError(f"Caminho de demonstração inválido: {relativo}")

    destino.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destino.parent) as temporario:
        temporario.write(conteudo)
        temporario.flush()
        os.fsync(temporario.fileno())
        try:
            os.link(temporario.name, destino)
        except FileExistsError:
            if destino.read_bytes() != conteudo:
                raise RuntimeError(f"PDF existente diverge do seed: {relativo}") from None
        else:
            criados.append(destino)
