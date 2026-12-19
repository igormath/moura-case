import { connection } from "next/server";
import { backend } from "../server/backend";
import { currentSession, type Identity } from "../server/session";

async function checkBackend(): Promise<boolean> {
  try {
    const response = await backend("/health");
    if (!response.ok) return false;
    const health = await response.json();
    return health?.status === "ok" && health?.database === "ok";
  } catch {
    return false;
  }
}

async function listIdentities(): Promise<Identity[] | null> {
  try {
    const response = await backend("/auth/demo/users");
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  }
}

export default async function Home({
  searchParams,
}: {
  searchParams: Promise<{ erro?: string; sessao?: string }>;
}) {
  await connection();
  const [healthy, identities, session, { erro, sessao }] = await Promise.all([
    checkBackend(), listIdentities(), currentSession(), searchParams,
  ]);

  const user = session.state === "active" ? session.user : null;
  const notice = erro === "selecao"
    ? "Selecione uma identidade disponível."
    : erro === "indisponivel"
      ? "Não foi possível iniciar a sessão. Tente novamente."
      : null;

  return (
    <main className="identificacao">
      <header>
        <h1>Portal de documentos</h1>
        <p>Ambiente de demonstração com identidades fictícias.</p>
      </header>

      <section aria-labelledby="session-title">
        <h2 id="session-title">Sessão</h2>
        {user && (
          <>
            <p><strong>{user.nome}</strong> · {user.role === "FORNECEDOR" ? "Fornecedor" : "Aprovador Moura"}</p>
            {user.fornecedor && <p>{user.fornecedor}</p>}
            <p><a className="botao" href="/pedidos">Consultar pedidos</a></p>
          </>
        )}
        {session.state === "anonymous" && <p>Nenhuma sessão ativa.</p>}
        {(session.state === "invalid" || (session.state === "anonymous" && sessao === "expirada")) && <p>Sessão inválida ou expirada. Selecione uma identidade novamente.</p>}
        {session.state === "unavailable" && <p>Não foi possível verificar a sessão agora.</p>}
        {session.state !== "anonymous" && (
          <form action="/session/logout" method="post">
            <button className="secondary" type="submit">Sair</button>
          </form>
        )}
      </section>

      <section aria-labelledby="identity-title">
        <h2 id="identity-title">{user ? "Trocar identidade" : "Selecionar identidade"}</h2>
        {notice && <p role="alert">{notice}</p>}
        {identities?.length ? (
          <form action="/session/login" method="post">
            <label htmlFor="identity">Identidade fictícia</label>
            <select id="identity" name="identidade" defaultValue="" required>
              <option value="" disabled>Escolha uma identidade</option>
              {(["fornecedor", "aprovador"] as const).map((categoria) => {
                const grupo = identities.filter((identity) => identity.categoria === categoria);
                return grupo.length > 0 && (
                  <optgroup key={categoria} label={categoria === "fornecedor" ? "Fornecedores" : "Aprovadores"}>
                    {grupo.map((identity) => (
                      <option key={identity.id} value={`${categoria}:${identity.id}`}>
                        {identity.nome}{identity.fornecedor && ` · ${identity.fornecedor}`}
                      </option>
                    ))}
                  </optgroup>
                );
              })}
            </select>
            <button type="submit">{user ? "Trocar identidade" : "Iniciar sessão"}</button>
          </form>
        ) : <p>{identities ? "Nenhuma identidade disponível." : "Identidades indisponíveis no momento."}</p>}
      </section>

      <footer><details><summary>Diagnóstico do ambiente</summary><p>
        {healthy ? "API conectada ao PostgreSQL." : "Conexão com a API ou o PostgreSQL indisponível."}
      </p></details></footer>
    </main>
  );
}
