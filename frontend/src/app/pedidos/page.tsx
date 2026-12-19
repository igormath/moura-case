import { Suspense } from "react";
import { listarPedidos } from "../../server/consultas";
import { Data, ErroConsulta, modais, Situacao } from "./apresentacao";

async function ListaPedidos() {
  const pedidos = await listarPedidos();
  if (!pedidos) return <ErroConsulta />;
  if (!pedidos.length) return <p className="estado-vazio">Nenhum pedido disponível para esta identidade.</p>;

  return (
    <div className="tabela-pedidos" role="region" aria-label="Lista de pedidos" tabIndex={0}>
      <table>
        <thead>
          <tr>
            <th scope="col">Pedido</th>
            <th scope="col">Fornecedor</th>
            <th scope="col">País de origem</th>
            <th scope="col">Modal</th>
            <th scope="col">Data</th>
            <th scope="col">Situação geral</th>
          </tr>
        </thead>
        <tbody>
          {pedidos.map((pedido) => (
            <tr key={pedido.n_pedido}>
              <th scope="row"><a href={`/pedidos/${encodeURIComponent(pedido.n_pedido)}`}>{pedido.n_pedido}</a></th>
              <td>{pedido.fornecedor}</td>
              <td>{pedido.pais_origem}</td>
              <td>{modais[pedido.modal]}</td>
              <td><Data valor={pedido.data} /></td>
              <td><Situacao estado={pedido.estado} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function PedidosPage() {
  return (
    <>
      <h1>Pedidos de compra</h1>
      <Suspense fallback={<p role="status">Carregando pedidos…</p>}>
        <ListaPedidos />
      </Suspense>
    </>
  );
}
