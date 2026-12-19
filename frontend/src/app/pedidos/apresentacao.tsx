import type { Decisao, Estado, Modal, Versao } from "../../server/consultas";

const estados: Record<Estado, string> = {
  PENDENTE: "Pendente",
  EM_ANALISE: "Em análise",
  APROVADO: "Aprovado",
  REJEITADO: "Rejeitado",
};

export const modais: Record<Modal, string> = {
  MARITIMO: "Marítimo",
  AEREO: "Aéreo",
  RODOVIARIO: "Rodoviário",
};

const data = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeZone: "UTC" });
const dataHora = new Intl.DateTimeFormat("pt-BR", {
  dateStyle: "short",
  timeStyle: "short",
  timeZone: "America/Recife",
});

export function Data({ valor, comHora = false }: { valor: string; comHora?: boolean }) {
  return <time dateTime={valor}>{(comHora ? dataHora : data).format(new Date(valor))}</time>;
}

export function Situacao({ estado }: { estado: Estado }) {
  return <span className={`situacao situacao-${estado.toLowerCase()}`}>{estados[estado]}</span>;
}

export function DadosVersao({ versao }: { versao: Versao }) {
  return (
    <>
      <p>{versao.nome_arquivo}</p>
      <p>Enviado por {versao.autor} em <Data valor={versao.enviado_em} comHora /></p>
    </>
  );
}

export function DadosDecisao({ decisao }: { decisao: Decisao }) {
  return (
    <>
      <p>Decisão de {decisao.aprovador} em <Data valor={decisao.decidido_em} comHora /></p>
      {decisao.motivo && <p><strong>Motivo</strong> · {decisao.motivo}</p>}
    </>
  );
}

export function AbrirPdf({ versao }: { versao: Versao }) {
  return (
    <a href={`/documentos/versoes/${versao.id}/pdf`} target="_blank" rel="noopener">
      Abrir PDF da versão {versao.numero_versao} (nova aba)
    </a>
  );
}

export function ErroConsulta() {
  return <p role="alert">Não foi possível consultar os dados agora. Recarregue a página para tentar novamente.</p>;
}
