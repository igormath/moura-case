import { connection } from "next/server";

async function checkBackend(): Promise<boolean> {
  const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

  try {
    const response = await fetch(new URL("/health", backendUrl), {
      cache: "no-store",
      signal: AbortSignal.timeout(4000),
    });
    if (!response.ok) return false;

    const health = await response.json();
    return health?.status === "ok" && health?.database === "ok";
  } catch {
    return false;
  }
}

export default async function Home() {
  await connection();
  const backendHealthy = await checkBackend();

  return (
    <main>
      <h1>Case Técnico Moura</h1>
      <p>
        {backendHealthy
          ? "API conectada ao PostgreSQL."
          : "Conexão com a API ou o PostgreSQL indisponível."}
      </p>
    </main>
  );
}
