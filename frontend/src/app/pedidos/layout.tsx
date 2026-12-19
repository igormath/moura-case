import type { ReactNode } from "react";
import { redirect } from "next/navigation";
import { currentSession } from "../../server/session";
import { ErroConsulta } from "./apresentacao";

export default async function PedidosLayout({ children }: { children: ReactNode }) {
  const session = await currentSession();
  if (session.state === "anonymous" || session.state === "invalid") redirect("/?sessao=expirada");
  if (session.state !== "active") return <main><ErroConsulta /><a href="/">Voltar ao portal</a></main>;

  const { user } = session;
  return (
    <main className="pedidos">
      <header className="portal-header">
        <nav aria-label="Navegação principal">
          <a href="/">Portal e identidades</a>
          <a href="/pedidos">Pedidos</a>
        </nav>
        <div>
          <p><strong>{user.nome}</strong> · {user.fornecedor ?? "Aprovador Moura"}</p>
          <form action="/session/logout" method="post">
            <button className="secondary" type="submit">Sair</button>
          </form>
        </div>
      </header>
      {children}
    </main>
  );
}
