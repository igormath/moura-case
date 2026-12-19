import "server-only";

import { cookies } from "next/headers";
import { NextResponse } from "next/server";
import { cache } from "react";
import { backend, type ResourcePath } from "./backend";

const cookieName = "moura_session";
const noStore = { "Cache-Control": "private, no-store" };

export type Identity = {
  id: string;
  categoria: "fornecedor" | "aprovador";
  nome: string;
  fornecedor: string | null;
};

type CurrentSession =
  | { state: "active"; user: Identity & { role: "FORNECEDOR" | "APROVADOR" } }
  | { state: "anonymous" | "invalid" | "unavailable" };

function sessionConfig() {
  const origin = new URL(process.env.SESSION_ORIGIN ?? "http://localhost:3000");
  const secureOption = process.env.SESSION_COOKIE_SECURE;
  if (!["http:", "https:"].includes(origin.protocol) ||
      origin.href !== origin.origin + "/" || origin.username || origin.password) {
    throw new Error("SESSION_ORIGIN deve conter apenas a origem HTTP ou HTTPS.");
  }
  if (secureOption && secureOption !== "true" && secureOption !== "false") {
    throw new Error("SESSION_COOKIE_SECURE deve ser true ou false.");
  }
  return { origin: origin.origin, secure: origin.protocol === "https:" || secureOption === "true" };
}

export function validOrigin(request: Request) {
  return request.headers.get("origin") === sessionConfig().origin;
}

export function rejectOrigin() {
  return new NextResponse("Origem não autorizada.", { status: 403, headers: noStore });
}

export function sessionRedirect(error?: "selecao" | "indisponivel") {
  return new NextResponse(null, {
    status: 303,
    headers: { ...noStore, Location: error ? "/?erro=" + error : "/" },
  });
}

export function setSession(response: NextResponse, token: string, expiresAt: number) {
  response.cookies.set(cookieName, token, {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    secure: sessionConfig().secure,
    expires: new Date(expiresAt * 1000),
  });
}

async function sessionToken() {
  return (await cookies()).get(cookieName)?.value;
}

export async function sessionResource(path: ResourcePath, options?: RequestInit) {
  const token = await sessionToken();
  if (!token) return null;
  const headers = new Headers(options?.headers);
  headers.set("Authorization", "Bearer " + token);
  return backend(path, { ...options, headers });
}

export const currentSession = cache(async (): Promise<CurrentSession> => {
  const token = await sessionToken();
  if (!token) return { state: "anonymous" };
  try {
    const response = await backend("/auth/me", {
      headers: { Authorization: "Bearer " + token },
    });
    if (response.status === 401) return { state: "invalid" };
    if (response.ok) return { state: "active", user: await response.json() };
  } catch {
    return { state: "unavailable" };
  }
  return { state: "unavailable" };
});
