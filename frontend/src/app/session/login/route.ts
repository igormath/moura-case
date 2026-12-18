import { backend } from "../../../server/backend";
import { rejectOrigin, sessionRedirect, setSession, validOrigin } from "../../../server/session";

export async function POST(request: Request) {
  if (!validOrigin(request)) return rejectOrigin();

  const form = await request.formData().catch(() => null);
  const selection = form?.get("identidade");
  if (typeof selection !== "string" || !/^(fornecedor|aprovador):[1-9][0-9]{0,18}$/.test(selection)) {
    return sessionRedirect("selecao");
  }
  const [categoria, id] = selection.split(":");

  try {
    const api = await backend("/auth/demo/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ categoria, id }),
    });
    if (api.status === 401 || api.status === 422) return sessionRedirect("selecao");
    if (!api.ok) return sessionRedirect("indisponivel");

    const { access_token, expires_at } = await api.json();
    if (typeof access_token !== "string" || !access_token ||
        !Number.isSafeInteger(expires_at) || expires_at <= Date.now() / 1000) {
      return sessionRedirect("indisponivel");
    }
    const response = sessionRedirect();
    setSession(response, access_token, expires_at);
    return response;
  } catch {
    return sessionRedirect("indisponivel");
  }
}
