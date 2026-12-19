import { detalharPedido } from "../../../server/consultas";
import { currentSession } from "../../../server/session";
import { limiteUpload } from "../../../server/uploads";
import { AbrirPdf, Data, DadosDecisao, DadosVersao, ErroConsulta, modais, Situacao } from "../apresentacao";
import { RegistrarDecisao } from "./registrar-decisao";
import { EnvioPdf } from "./envio-pdf";

export default async function DetalhePage({ params }: { params: Promise<{ n_pedido: string }> }) {
  const { n_pedido } = await params;
  const [pedido, sessao] = await Promise.all([detalharPedido(n_pedido), currentSession()]);
  if (!pedido) return <ErroConsulta />;

  const fornecedor = sessao.state === "active" && sessao.user.role === "FORNECEDOR";
  const aprovador = sessao.state === "active" && sessao.user.role === "APROVADOR";
  const limite = fornecedor ? limiteUpload() : 0;
  const progresso = pedido.progresso_obrigatorio;
  return (
    <>
      <p className="voltar"><a href="/pedidos">Voltar à lista de pedidos</a></p>
      <h1>Pedido {pedido.n_pedido}</h1>
      <dl className="dados-pedido">
        <div><dt>Fornecedor</dt><dd>{pedido.fornecedor}</dd></div>
        <div><dt>País de origem</dt><dd>{pedido.pais_origem}</dd></div>
        <div><dt>Modal</dt><dd>{modais[pedido.modal]}</dd></div>
        <div><dt>Data</dt><dd><Data valor={pedido.data} /></dd></div>
        <div><dt>Situação geral</dt><dd><Situacao estado={pedido.estado} /></dd></div>
      </dl>
      <h2>Documentos do pedido</h2>
      <p id="progresso-documentos"><strong>{progresso.aprovados} de {progresso.total}</strong> documentos obrigatórios aprovados.</p>
      <progress max={progresso.total} value={progresso.aprovados} aria-labelledby="progresso-documentos" />
      <ul className="lista-documentos">
        {[...pedido.documentos].sort((a, b) => Number(b.obrigatorio) - Number(a.obrigatorio)).map((doc) => (
          <li key={doc.id}>
            <section aria-labelledby={`documento-${doc.id}`}>
              <header className="documento-header"><h3 id={`documento-${doc.id}`}>{doc.nome}</h3>
              <p>{doc.obrigatorio ? "Obrigatório" : "Opcional"} · <Situacao estado={doc.estado} /></p></header>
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
              {aprovador && doc.versao_atual && (
                <RegistrarDecisao id={doc.versao_atual.id}
                  numero={doc.versao_atual.numero_versao} disponivel={doc.estado === "EM_ANALISE"} />
              )}
              {fornecedor && <EnvioPdf id={doc.id} nome={doc.nome} estado={doc.estado} limite={limite} />}
            </section>
          </li>
        ))}
      </ul>
    </>
  );
}
