"use client";

import { useRef, useState, useTransition, type FormEvent } from "react";
import { useRouter } from "next/navigation";

export function RegistrarDecisao({
  id, numero, disponivel,
}: { id: string; numero: number; disponivel: boolean }) {
  const router = useRouter();
  const emEnvio = useRef(false);
  const [selecao, setSelecao] = useState<{ id: string; resultado: string }>();
  const [registrando, setRegistrando] = useState(false);
  const [atualizando, iniciarAtualizacao] = useTransition();
  const [mensagem, setMensagem] = useState<{ texto: string; erro: boolean }>();
  const ocupado = registrando || atualizando;
  const resultado = selecao?.id === id ? selecao.resultado : "";
  const rejeicao = resultado === "REJEITADO";

  async function registrar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!disponivel || emEnvio.current || ocupado) return;
    const motivo = String(new FormData(event.currentTarget).get("motivo") ?? "").trim();
    if (rejeicao && !motivo) {
      setMensagem({ texto: "Informe o motivo da rejeição.", erro: true });
      return;
    }

    emEnvio.current = true;
    setRegistrando(true);
    setMensagem(undefined);
    try {
      const resposta = await fetch(`/documentos/versoes/${id}/decisao`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ resultado, motivo: motivo || null }),
      });
      if (resposta.status === 401) {
        window.location.assign("/?sessao=expirada");
        return;
      }
      if (resposta.status === 201) {
        setMensagem({ texto: "Decisão registrada com sucesso.", erro: false });
        iniciarAtualizacao(() => router.refresh());
        return;
      }
      const dados = await resposta.json().catch(() => null);
      const detalhe = typeof dados?.detail === "string" ? dados.detail : "Não foi possível registrar a decisão.";
      setMensagem({ texto: detalhe, erro: true });
      if (resposta.status === 409) iniciarAtualizacao(() => router.refresh());
    } catch {
      setMensagem({ texto: "A conexão foi interrompida. Consulte o documento antes de tentar novamente.", erro: true });
    } finally {
      setRegistrando(false);
      emEnvio.current = false;
    }
  }

  return (
    <>
      {disponivel && (
        <form key={id} method="post" action={`/documentos/versoes/${id}/decisao`}
          onSubmit={registrar} className="registro-decisao">
          <label htmlFor={`resultado-${id}`}>Decisão da versão {numero}</label>
          <select id={`resultado-${id}`} name="resultado" value={resultado}
            onChange={(event) => setSelecao({ id, resultado: event.target.value })} required disabled={ocupado}>
            <option value="">Selecione uma decisão</option>
            <option value="APROVADO">Aprovar</option>
            <option value="REJEITADO">Rejeitar</option>
          </select>
          {resultado && (
            <>
              <label htmlFor={`motivo-${id}`}>{rejeicao ? "Motivo da rejeição" : "Motivo (opcional)"}{rejeicao && <span aria-hidden="true"> (obrigatório)</span>}</label>
              <textarea id={`motivo-${id}`} name="motivo" rows={3} required={rejeicao} disabled={ocupado} />
            </>
          )}
          <button type="submit" disabled={!resultado || ocupado}>
            {ocupado ? "Registrando…" : `Confirmar ${rejeicao ? "rejeição" : "aprovação"}`}
          </button>
        </form>
      )}
      {mensagem && <p role={mensagem.erro ? "alert" : "status"}>{mensagem.texto}</p>}
    </>
  );
}
