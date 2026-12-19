import "server-only";

export type ResourcePath =
  | "/pedidos"
  | `/pedidos/${string}`
  | `/documentos/${string}/versoes`
  | `/documentos/versoes/${string}/pdf`
  | `/documentos/versoes/${string}/decisao`;

type BackendPath = ResourcePath | "/health" | "/auth/demo/users" | "/auth/demo/login" | "/auth/me";

export function backend(path: BackendPath, options?: RequestInit) {
  const internalUrl = process.env.BACKEND_URL ?? "http://localhost:8000";
  return fetch(new URL(path, internalUrl), {
    ...options,
    cache: "no-store",
    redirect: "error",
    signal: options?.signal ?? AbortSignal.timeout(4000),
  });
}
