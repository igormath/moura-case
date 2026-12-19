import { notFound } from "next/navigation";
import { detalharPedido, listarVersoes } from "../../../../../server/consultas";
import { currentSession } from "../../../../../server/session";
import { RegistrarDecisao } from "../../registrar-decisao";
import { AbrirPdf, Data, ErroConsulta, Situacao } from "../../../apresentacao";

export default async function HistoricoPage({ params }: { params: Promise<{ n_pedido: string; id: string }> }) {
  const { n_pedido, id } = await params;
  const [pedido, sessao] = await Promise.all([detalharPedido(n_pedido), currentSession()]);
  const aprovador = sessao.state === "active" && sessao.user.role === "APROVADOR";
  if (!pedido) return <ErroConsulta />;
  const documento = pedido.documentos.find((doc) => doc.id === id);
  if (!documento) notFound();
  const versoes = await listarVersoes(documento.id);
  if (!versoes) return <ErroConsulta />;

  const eventos = versoes.flatMap((versao) => {
    const envio = { versao, data: versao.enviado_em, decisao: null };
    const decisao = versao.decisao;
    return decisao ? [envio, { versao, data: decisao.decidido_em, decisao }] : [envio];
  });

  // Date preserva milissegundos. O contrato também pode trazer microssegundos.
  const fracao = (data: string) => (data.match(/\.(\d+)/)?.[1] ?? "").padEnd(6, "0");
  eventos.sort((a, b) =>
    Date.parse(b.data) - Date.parse(a.data) ||
    fracao(b.data).localeCompare(fracao(a.data)) ||
    b.versao.numero_versao - a.versao.numero_versao ||
    Number(Boolean(b.decisao)) - Number(Boolean(a.decisao))
  );

  return (
    <>
      <p className="voltar"><a href={`/pedidos/${encodeURIComponent(pedido.n_pedido)}`}>Voltar ao pedido {pedido.n_pedido}</a></p>
      <h1>Histórico documental</h1>
      <p>{documento.nome} · <Situacao estado={documento.estado} /></p>
      {eventos.length === 0 ? (
        <p className="estado-vazio">Nenhuma versão enviada para este documento.</p>
      ) : (
        <ol className="linha-tempo" role="list" aria-label="Eventos do documento">
          {eventos.map(({ versao, data, decisao }) => {
            const idEvento = `${decisao ? "decisao" : "envio"}-${versao.id}`;
            const tipo = decisao
              ? decisao.resultado === "APROVADO" ? "Aprovação" : "Rejeição"
              : versao.numero_versao === 1 ? "Envio inicial" : "Reenvio";
            return (
              <li key={idEvento}>
                <section aria-labelledby={idEvento}>
                  <h2 id={idEvento}>{tipo} · Versão {versao.numero_versao}</h2>
                  <p className="evento-meta">
                    <strong>{versao.atual ? "Versão vigente" : "Versão anterior"}</strong>
                    {" · "}<Data valor={data} comHora />
                    {" · "}{decisao?.aprovador ?? versao.autor}
                  </p>
                  {decisao ? (
                    <>
                      <p><Situacao estado={decisao.resultado} /></p>
                      {decisao.motivo && <p className="motivo"><strong>Motivo</strong> · {decisao.motivo}</p>}
                    </>
                  ) : <p>{versao.nome_arquivo}</p>}
                  <AbrirPdf versao={versao} />
                  {!decisao && aprovador && versao.atual && (
                    <RegistrarDecisao id={versao.id} numero={versao.numero_versao}
                      disponivel={versao.estado === "EM_ANALISE"} />
                  )}
                </section>
              </li>
            );
          })}
        </ol>
      )}
    </>
  );
}
