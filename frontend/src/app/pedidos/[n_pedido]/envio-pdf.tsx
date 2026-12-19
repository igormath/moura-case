"use client";

import { useRef, useState, useTransition, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import type { Estado } from "../../../server/consultas";

export function EnvioPdf({
  id, estado, limite, nome,
}: { id: string; estado: Estado; limite: number; nome: string }) {
  const router = useRouter();
  const [enviando, setEnviando] = useState(false);
  const [atualizando, iniciarAtualizacao] = useTransition();
  const [mensagem, setMensagem] = useState<{ texto: string; erro: boolean }>();
  const emEnvio = useRef(false);
  const ocupado = enviando || atualizando;
  const permiteEnvio = estado === "PENDENTE" || estado === "REJEITADO";
  const acao = estado === "REJEITADO" ? "Reenviar PDF" : "Enviar PDF";
  const maximo = limite % (1024 * 1024) === 0
    ? `${limite / (1024 * 1024)} MiB`
    : `${limite.toLocaleString("pt-BR")} bytes`;

  async function enviar(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (emEnvio.current || ocupado) return;
    const dados = new FormData(event.currentTarget);
    const arquivo = dados.get("arquivo");
    if (!(arquivo instanceof File) || !arquivo.size || !/\.pdf$/i.test(arquivo.name) || arquivo.size > limite) {
      setMensagem({ texto: `Selecione um PDF de até ${maximo}.`, erro: true });
      return;
    }
    emEnvio.current = true;
    setEnviando(true);
    setMensagem(undefined);
    try {
      const resposta = await fetch(`/documentos/${id}/versoes`, { method: "POST", body: dados });
      if (resposta.status === 401) {
        window.location.assign("/?sessao=expirada");
        return;
      }
      if (resposta.status === 201) {
        setMensagem({ texto: "PDF enviado com sucesso.", erro: false });
        iniciarAtualizacao(() => router.refresh());
        return;
      }
      const dadosErro = await resposta.json().catch(() => null);
      const detalhe = typeof dadosErro?.detail === "string" ? dadosErro.detail : "Não foi possível enviar o PDF.";
      setMensagem({ texto: detalhe, erro: true });
      if (resposta.status === 409) iniciarAtualizacao(() => router.refresh());
    } catch {
      setMensagem({ texto: "A conexão foi interrompida. Consulte o documento antes de tentar novamente.", erro: true });
    } finally {
      setEnviando(false);
      emEnvio.current = false;
    }
  }

  return (
    <>
      {permiteEnvio && (
        <form method="post" encType="multipart/form-data" action={`/documentos/${id}/versoes`}
          onSubmit={enviar} className="envio-pdf">
          <label htmlFor={`arquivo-${id}`}>Selecionar PDF de {nome}</label>
          <input id={`arquivo-${id}`} name="arquivo" type="file" accept=".pdf,application/pdf"
            aria-describedby={`limite-${id}`} required disabled={ocupado} />
          <p id={`limite-${id}`}>PDF de até {maximo}.</p>
          <button type="submit" disabled={ocupado}>
            {enviando ? "Enviando…" : acao}
          </button>
        </form>
      )}
      {estado === "EM_ANALISE" && <p>Aguarda decisão.</p>}
      {mensagem && <p role={mensagem.erro ? "alert" : "status"}>{mensagem.texto}</p>}
    </>
  );
}
