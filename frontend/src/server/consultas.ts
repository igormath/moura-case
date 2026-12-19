import "server-only";

import { notFound, redirect } from "next/navigation";
import { sessionResource } from "./session";

export type Estado = "PENDENTE" | "EM_ANALISE" | "APROVADO" | "REJEITADO";
export type Modal = "MARITIMO" | "AEREO" | "RODOVIARIO";

type Pedido = {
  n_pedido: string;
  fornecedor: string;
  pais_origem: string;
  modal: Modal;
  data: string;
  estado: Estado;
};

export type Decisao = {
  resultado: "APROVADO" | "REJEITADO";
  motivo: string | null;
  aprovador: string;
  decidido_em: string;
};

export type Versao = {
  id: string;
  numero_versao: number;
  nome_arquivo: string;
  tamanho_bytes: string;
  enviado_em: string;
  autor: string;
};

type Documento = {
  id: string;
  codigo: string;
  nome: string;
  obrigatorio: boolean;
  estado: Estado;
  versao_atual: Versao | null;
  decisao_atual: Decisao | null;
};

type PedidoDetalhe = Pedido & {
  documentos: Documento[];
  progresso_obrigatorio: { total: number; aprovados: number };
};

type VersaoHistorico = Versao & { atual: boolean; estado: Estado; decisao: Decisao | null };

async function consultar<T>(path: Parameters<typeof sessionResource>[0]): Promise<T | null> {
  const response = await sessionResource(path).catch(() => undefined);
  if (response === null || response?.status === 401) redirect("/?sessao=expirada");
  if (response?.status === 404) notFound();
  if (!response?.ok) return null;
  return response.json().catch(() => null);
}

export function listarPedidos() {
  return consultar<Pedido[]>("/pedidos");
}

export function detalharPedido(numero: string) {
  // Impede que os segmentos especiais de URL alterem a rota consultada.
  if (!numero || numero === "." || numero === "..") notFound();
  return consultar<PedidoDetalhe>(`/pedidos/${encodeURIComponent(numero)}`);
}

export function listarVersoes(id: string) {
  return consultar<VersaoHistorico[]>(`/documentos/${id}/versoes`);
}
