import "server-only";

export function backend(
  path: "/health" | "/auth/demo/users" | "/auth/demo/login" | "/auth/me",
  options?: RequestInit,
) {
  const internalUrl = process.env.BACKEND_URL ?? "http://localhost:8000";
  return fetch(new URL(path, internalUrl), {
    ...options,
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(4000),
  });
}
