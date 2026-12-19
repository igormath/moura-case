import { notFound } from "next/navigation";
import { detalharPedido, listarVersoes } from "../../../../../server/consultas";
import { currentSession } from "../../../../../server/session";
import { RegistrarDecisao } from "../../registrar-decisao";
import { AbrirPdf, DadosDecisao, DadosVersao, ErroConsulta, Situacao } from "../../../apresentacao";

export default async function HistoricoPage({ params }: { params: Promise<{ n_pedido: string; id: string }> }) {
  const { n_pedido, id } = await params;
  const [pedido, sessao] = await Promise.all([detalharPedido(n_pedido), currentSession()]);
  const aprovador = sessao.state === "active" && sessao.user.role === "APROVADOR";
  if (!pedido) return <ErroConsulta />;
  const documento = pedido.documentos.find((doc) => doc.id === id);
  if (!documento) notFound();
  const versoes = await listarVersoes(documento.id);
  if (!versoes) return <ErroConsulta />;

  return (
    <>
      <p><a href={`/pedidos/${encodeURIComponent(pedido.n_pedido)}`}>Voltar ao pedido {pedido.n_pedido}</a></p>
      <h1>Histórico de versões</h1>
      <p>{documento.nome}</p>
      {!versoes.length && <p>Nenhuma versão enviada para este documento.</p>}
      <ul className="lista-documentos">
        {versoes.map((versao) => (
          <li key={versao.id}>
            <section aria-labelledby={`versao-${versao.id}`}>
              <h2 id={`versao-${versao.id}`}>Versão {versao.numero_versao} · {versao.atual ? "Atual" : "Anterior"}</h2>
              <p><Situacao estado={versao.estado} /></p>
              <DadosVersao versao={versao} />
              {versao.decisao && <DadosDecisao decisao={versao.decisao} />}
              <AbrirPdf versao={versao} />
              {aprovador && (
                <RegistrarDecisao id={versao.id} numero={versao.numero_versao}
                  disponivel={versao.atual && versao.estado === "EM_ANALISE"} />
              )}
            </section>
          </li>
        ))}
      </ul>
    </>
  );
}
