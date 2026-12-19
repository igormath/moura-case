import { rejectOrigin, sessionResource, validOrigin } from "../../../../../server/session";

const headersPrivados = { "Cache-Control": "private, no-store" };

function erro(status: number, detail: string) {
  return Response.json({ detail }, { status, headers: headersPrivados });
}

export async function POST(request: Request, { params }: { params: Promise<{ id: string }> }) {
  if (!validOrigin(request)) return rejectOrigin();

  const { id } = await params;
  const versao = /^[1-9][0-9]{0,18}$/.test(id) ? id : "invalido";
  const contentType = request.headers.get("Content-Type");
  const body = await request.text().catch(() => null);
  if (body === null) return erro(422, "Não foi possível ler os dados da decisão.");

  const api = await sessionResource(`/documentos/versoes/${versao}/decisao`, {
    method: "POST",
    headers: contentType ? { "Content-Type": contentType } : undefined,
    body,
    signal: AbortSignal.any([request.signal, AbortSignal.timeout(15_000)]),
  }).catch(() => undefined);

  if (api === null) return erro(401, "Inicie uma sessão para registrar a decisão.");
  if (!api) return erro(503, "Serviço indisponível. Consulte o documento antes de tentar novamente.");

  const headers = new Headers(headersPrivados);
  for (const name of ["Content-Type", "WWW-Authenticate"]) {
    const value = api.headers.get(name);
    if (value) headers.set(name, value);
  }
  return new Response(api.body, { status: api.status, headers });
}
