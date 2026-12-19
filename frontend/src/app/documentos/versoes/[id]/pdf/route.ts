import { sessionResource } from "../../../../../server/session";

const responseHeaders = {
  "Cache-Control": "private, no-store",
  "X-Content-Type-Options": "nosniff",
};

export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const versaoId = /^[1-9][0-9]{0,18}$/.test(id) ? id : "invalido";
  const headers = new Headers({ "Accept-Encoding": "identity" });
  for (const name of ["Range", "If-Range"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const api = await sessionResource(`/documentos/versoes/${versaoId}/pdf`, {
    headers, signal: request.signal,
  }).catch(() => undefined);

  if (!api) {
    return new Response(api === null ? "Inicie uma sessão para visualizar o PDF." : "Serviço indisponível.",
      { status: api === null ? 401 : 503, headers: responseHeaders });
  }

  const forwarded = new Headers(responseHeaders);
  for (const name of [
    "Content-Type", "Content-Disposition", "Content-Length", "Content-Range",
    "Accept-Ranges", "ETag", "Last-Modified", "WWW-Authenticate",
  ]) {
    const value = api.headers.get(name);
    if (value) forwarded.set(name, value);
  }
  return new Response(api.body, { status: api.status, headers: forwarded });
}
