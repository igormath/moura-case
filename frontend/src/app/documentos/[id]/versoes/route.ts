import { rejectOrigin, sessionResource, validOrigin } from "../../../../server/session";
import { limiteUpload, sobrecargaMultipart } from "../../../../server/uploads";

const headersPrivados = { "Cache-Control": "private, no-store" };

function erro(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: headersPrivados });
}

export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
  if (!validOrigin(request)) return rejectOrigin();

  const { id } = await params;
  const documento = /^[1-9][0-9]{0,18}$/.test(id) ? id : "invalido";
  const contentType = request.headers.get("Content-Type");
  const limite = limiteUpload() + sobrecargaMultipart;
  let recebido = 0;
  let excedido = false;
  const body = request.body?.pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
    transform(bloco, controller) {
      recebido += bloco.byteLength;
      if (recebido > limite) {
        excedido = true;
        controller.error(new Error("Limite do corpo excedido."));
        return;
      }
      controller.enqueue(bloco);
    },
  }));

  const options: RequestInit & { duplex: "half" } = {
    method: "POST",
    headers: contentType ? { "Content-Type": contentType } : undefined,
    body,
    duplex: "half",
    signal: AbortSignal.any([request.signal, AbortSignal.timeout(120_000)]),
  };
  const api = await sessionResource(`/documentos/${documento}/versoes`, options).catch(() => undefined);

  if (excedido) return erro(413, "O envio excede o limite de tamanho.");
  if (api === null) return erro(401, "Inicie uma sessão para enviar o PDF.");
  if (!api) return erro(503, "Serviço indisponível. Consulte o documento antes de tentar novamente.");

  const headers = new Headers(headersPrivados);
  for (const name of ["Content-Type", "WWW-Authenticate"]) {
    const value = api.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(api.body, { status: api.status, headers });
}
