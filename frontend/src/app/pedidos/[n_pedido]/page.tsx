import { detalharPedido } from "../../../server/consultas";
import { AbrirPdf, Data, DadosDecisao, DadosVersao, ErroConsulta, modais, Situacao } from "../apresentacao";

export default async function DetalhePage({ params }: { params: Promise<{ n_pedido: string }> }) {
  const { n_pedido } = await params;
  const pedido = await detalharPedido(n_pedido);
  if (!pedido) return <ErroConsulta />;

  const progresso = pedido.progresso_obrigatorio;
  return (
    <>
      <h1>Pedido {pedido.n_pedido}</h1>
      <dl className="dados-pedido">
        <div><dt>Fornecedor</dt><dd>{pedido.fornecedor}</dd></div>
        <div><dt>País de origem</dt><dd>{pedido.pais_origem}</dd></div>
        <div><dt>Modal</dt><dd>{modais[pedido.modal]}</dd></div>
        <div><dt>Data</dt><dd><Data valor={pedido.data} /></dd></div>
        <div><dt>Situação geral</dt><dd><Situacao estado={pedido.estado} /></dd></div>
      </dl>
      <h2>Documentos do pedido</h2>
      <p><strong>{progresso.aprovados} de {progresso.total}</strong> documentos obrigatórios aprovados.</p>
      <ul className="lista-documentos">
        {pedido.documentos.map((doc) => (
          <li key={doc.id}>
            <section aria-labelledby={`documento-${doc.id}`}>
              <h3 id={`documento-${doc.id}`}>{doc.nome}</h3>
              <p>{doc.obrigatorio ? "Obrigatório" : "Opcional"} · <Situacao estado={doc.estado} /></p>
              {doc.versao_atual && (
                <>
                  <p><strong>Versão atual {doc.versao_atual.numero_versao}</strong></p>
                  <DadosVersao versao={doc.versao_atual} />
                </>
              )}
              {doc.decisao_atual && <DadosDecisao decisao={doc.decisao_atual} />}
              <nav className="acoes-documento" aria-label={`Opções de ${doc.nome}`}>
                <a href={`/pedidos/${encodeURIComponent(n_pedido)}/documentos/${doc.id}`}>Ver histórico</a>
                {doc.versao_atual && <AbrirPdf versao={doc.versao_atual} />}
              </nav>
            </section>
          </li>
        ))}
      </ul>
    </>
  );
}
