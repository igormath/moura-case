import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { writeFile } from "node:fs/promises";

if (process.env.MOURA_TEST_ISOLATED_DB !== "1" || !process.env.PLAYWRIGHT_MODULE) {
  throw new Error("Use um Compose descartável e configure MOURA_TEST_ISOLATED_DB e PLAYWRIGHT_MODULE.");
}
const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_MODULE);
const baseURL = process.env.TEST_FRONTEND_URL ?? "http://localhost:3000";
const browser = await chromium.launch({
  executablePath: process.env.CHROME_EXECUTABLE,
});
const timeout = setTimeout(() => {
  console.error("O fluxo do navegador excedeu 150 segundos.");
  void browser.close();
}, 150_000);
try {
  const context = await browser.newContext({ baseURL });
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);

  async function selecionar(nome) {
    await page.goto("/");
    const identidade = page.getByLabel("Identidade fictícia");
    const opcao = identidade.locator("option").filter({ hasText: nome });
    await identidade.selectOption(await opcao.getAttribute("value"));
    await page.getByRole("button", { name: /Iniciar sessão|Trocar identidade/ }).click();
    await page.getByRole("link", { name: "Consultar pedidos" }).click();
  }

  async function abrirPedido(numero) {
    await page.getByRole("link", { name: numero, exact: true }).click();
    await page.getByRole("heading", { name: "Pedido " + numero, exact: true }).waitFor();
  }

  function secao(pagina, nome) {
    return pagina.getByRole("region", { name: nome });
  }

  function situacao(pagina) {
    return pagina.locator(".dados-pedido .situacao");
  }

  async function selecionarPdf(documento, nome, buffer) {
    await documento.locator('input[type="file"]').setInputFiles({ name: nome, mimeType: "application/pdf", buffer });
  }

  async function enviar(documento, acao, status, pagina = page) {
    const resposta = pagina.waitForResponse(res => res.request().method() === "POST" &&
      /\/documentos\/\d+\/versoes$/.test(res.url()));
    await documento.getByRole("button", { name: acao, exact: true }).click();
    const envio = await resposta;
    assert.equal(envio.status(), status);
  }

  await selecionar("Bruno Exemplo");
  await abrirPedido("4500012590");
  const urlDetalhe = page.url();
  await secao(page, "Bill of Lading").getByRole("link", { name: "Ver histórico" }).click();
  await page.getByRole("heading", { name: "Envio inicial · Versão 1" }).waitFor();
  assert.equal(await page.getByRole("list", { name: "Eventos do documento" }).getByRole("listitem").count(), 1);
  await page.getByText("Em análise", { exact: true }).waitFor();
  await page.goto(urlDetalhe);
  await secao(page, "Packing List (lista de volumes)").getByRole("link", { name: "Ver histórico" }).click();
  await page.getByText("Nenhuma versão enviada para este documento.").waitFor();
  assert.equal(await page.getByRole("list", { name: "Eventos do documento" }).count(), 0);
  await page.goto(urlDetalhe);

  const invoiceRejeitada = secao(page, "Invoice (fatura comercial)");
  await invoiceRejeitada.getByText("Dados divergentes no documento fictício.").waitFor();
  const urlHistorico = await invoiceRejeitada.getByRole("link", { name: "Abrir PDF da versão 1", exact: false })
    .getAttribute("href");
  const anterior = await page.request.get(urlHistorico);
  assert.equal(anterior.status(), 200);
  const pdf = await anterior.body();
  assert.equal(pdf.subarray(0, 5).toString(), "%PDF-");

  await page.getByRole("link", { name: "Pedidos", exact: true }).click();
  await abrirPedido("4500012594");
  const invoice = secao(page, "Invoice (fatura comercial)");
  const packing = secao(page, "Packing List (lista de volumes)");
  await invoice.getByText("PDF de até 10 MiB.").waitFor();
  const outraAba = await context.newPage();
  await outraAba.goto(page.url());
  const atrasado = secao(outraAba, "Invoice (fatura comercial)");
  await selecionarPdf(atrasado, "duplicado.pdf", pdf);

  let liberar;
  const atraso = new Promise(resolve => { liberar = resolve; });
  await page.route("**/documentos/*/versoes", async route => {
    await atraso;
    await route.continue();
  }, { times: 1 });
  await selecionarPdf(invoice, "invoice-nova.pdf", pdf);
  const respostaEmAndamento = page.waitForResponse(res => res.request().method() === "POST" &&
    /\/documentos\/\d+\/versoes$/.test(res.url()));
  await invoice.getByRole("button", { name: "Enviar PDF", exact: true }).click();
  const enviando = invoice.getByRole("button", { name: "Enviando…" });
  try {
    await enviando.waitFor();
    assert.equal(await enviando.isDisabled(), true);
  } finally {
    liberar();
  }
  const inicial = await respostaEmAndamento;
  assert.equal(inicial.status(), 201);
  await invoice.getByText("PDF enviado com sucesso.").waitFor();
  await invoice.getByText("Em análise", { exact: true }).waitFor();
  await invoice.getByText("Versão atual 1").waitFor();
  const urlInicial = await invoice.getByRole("link", { name: /Abrir PDF da versão 1/ }).getAttribute("href");
  assert.equal(await situacao(page).textContent(), "Pendente");
  console.log("Primeiro envio e atualização do pedido conferidos.");

  await enviar(atrasado, "Enviar PDF", 409, outraAba);
  await atrasado.getByRole("alert").getByText("O estado atual do documento não permite um novo envio.").waitFor();
  await atrasado.getByText("Em análise", { exact: true }).waitFor();
  await outraAba.close();
  console.log("Conflito entre abas conferido.");

  await selecionarPdf(packing, "packing-novo.pdf", pdf);
  await enviar(packing, "Enviar PDF", 201);
  await page.waitForFunction(() => document.querySelector(".dados-pedido .situacao")?.textContent === "Em análise");
  await page.getByText("0 de 2", { exact: true }).waitFor();
  const urlSegundo = await packing.getByRole("link", { name: /Abrir PDF da versão 1/ }).getAttribute("href");

  await page.getByRole("link", { name: "Pedidos", exact: true }).click();
  await abrirPedido("4500012590");
  await selecionarPdf(invoiceRejeitada, "invoice-corrigida.pdf", pdf);
  await enviar(invoiceRejeitada, "Reenviar PDF", 201);
  await invoiceRejeitada.getByText("Versão atual 2").waitFor();
  assert.equal(await situacao(page).textContent(), "Pendente");
  await invoiceRejeitada.getByRole("link", { name: "Ver histórico" }).click();
  await page.getByRole("heading", { name: "Reenvio · Versão 2" }).waitFor();
  await page.getByRole("heading", { name: "Envio inicial · Versão 1" }).waitFor();
  await page.getByText("Dados divergentes no documento fictício.").waitFor();
  const linkNovo = page.getByRole("link", { name: "Abrir PDF da versão 2", exact: false });
  const urlAtual = await linkNovo.getAttribute("href");
  const abrindo = context.waitForEvent("response", {
    predicate: res => new URL(res.url()).pathname === urlAtual, timeout: 10_000,
  });
  await linkNovo.click();
  assert.equal((await abrindo).status(), 200);
  for (const url of [urlAtual, urlHistorico]) {
    const resposta = await page.request.get(url);
    assert.equal(resposta.status(), 200);
    assert.deepEqual(await resposta.body(), pdf);
  }
  console.log("Reenvio, histórico e abertura do PDF conferidos.");

  await selecionar("Ana Exemplo");
  assert.equal(await page.getByRole("link", { name: "4500012590" }).count(), 0);
  assert.equal((await page.goto("/pedidos/4500012590")).status(), 404);
  assert.equal((await page.request.get(urlAtual)).status(), 404);
  await selecionar("Carla Exemplo");
  await abrirPedido("4500012590");
  assert.equal(await page.locator('input[type="file"]').count(), 0);
  assert.equal((await page.request.get(urlAtual)).status(), 200);
  assert.equal((await page.request.get(urlHistorico)).status(), 200);

  await selecionar("Bruno Exemplo");
  await abrirPedido("4500012592");
  const pendente = secao(page, "Invoice (fatura comercial)");
  await selecionarPdf(pendente, "sessao-invalida.pdf", pdf);
  await context.addCookies([{ name: "moura_session", value: "invalida", url: baseURL, httpOnly: true }]);
  await pendente.getByRole("button", { name: "Enviar PDF", exact: true }).click();
  await page.waitForURL("**/?sessao=expirada");
  await page.getByText("Sessão inválida ou expirada.", { exact: false }).waitFor();

  console.log("Chrome: fluxo de upload da Fase 5 conferido.");

  const resultadoInvoice = "Corrigir o valor da Invoice";
  const pedidoCiclo = "4500012594";
  const escolherDecisao = (documento, resultado) => documento.getByLabel(/Decisão da versão/).selectOption(resultado);

  async function registrar(documento, acao, status, pagina = page) {
    const resposta = pagina.waitForResponse(res => res.request().method() === "POST" &&
      /\/documentos\/versoes\/\d+\/decisao$/.test(res.url()));
    await documento.getByRole("button", { name: acao, exact: true }).click();
    const registro = await resposta;
    assert.equal(registro.status(), status);
  }

  await selecionar("Bruno Exemplo");
  await abrirPedido(pedidoCiclo);
  assert.equal(await page.getByLabel(/Decisão da versão/).count(), 0);
  await selecionar("Carla Exemplo");
  await abrirPedido(pedidoCiclo);
  const abaDecisao = await context.newPage();
  await abaDecisao.goto(page.url());
  const invoiceDesatualizada = secao(abaDecisao, "Invoice (fatura comercial)");
  await escolherDecisao(invoiceDesatualizada, "APROVADO");

  const abrindoInicial = context.waitForEvent("response", {
    predicate: res => new URL(res.url()).pathname === urlInicial, timeout: 10_000,
  });
  await invoice.getByRole("link", { name: /Abrir PDF da versão 1/ }).click();
  assert.equal((await abrindoInicial).status(), 200);
  await escolherDecisao(invoice, "REJEITADO");
  const motivo = invoice.getByLabel("Motivo da rejeição");
  const confirmar = invoice.getByRole("button", { name: "Confirmar rejeição" });
  await confirmar.click();
  assert.equal(await motivo.evaluate(campo => campo.validity.valueMissing), true);
  await motivo.fill("   ");
  await confirmar.click();
  await invoice.getByRole("alert").getByText("Informe o motivo da rejeição.").waitFor();
  await motivo.fill(resultadoInvoice);

  let liberarDecisao;
  const atrasoDecisao = new Promise(resolve => { liberarDecisao = resolve; });
  await page.route("**/documentos/versoes/*/decisao", async route => {
    await atrasoDecisao;
    await route.continue();
  }, { times: 1 });
  const registroRejeicao = registrar(invoice, "Confirmar rejeição", 201);
  try {
    const registrando = invoice.getByRole("button", { name: "Registrando…" });
    await registrando.waitFor();
    assert.equal(await registrando.isDisabled(), true);
  } finally {
    liberarDecisao();
  }
  await registroRejeicao;
  await invoice.getByRole("status").getByText("Decisão registrada com sucesso.").waitFor();
  await invoice.getByLabel(/Decisão da versão/).waitFor({ state: "detached" });
  assert.equal(await situacao(page).textContent(), "Rejeitado");
  await registrar(invoiceDesatualizada, "Confirmar aprovação", 409, abaDecisao);
  await invoiceDesatualizada.getByRole("alert").getByText(/Somente a versão atual/).waitFor();
  await invoiceDesatualizada.getByText(resultadoInvoice).waitFor();
  await invoiceDesatualizada.getByLabel(/Decisão da versão/).waitFor({ state: "detached" });
  await abaDecisao.close();

  await selecionar("Bruno Exemplo");
  await abrirPedido(pedidoCiclo);
  await invoice.getByText(resultadoInvoice).waitFor();
  assert.equal(await page.getByLabel(/Decisão da versão/).count(), 0);
  // Usa outro PDF válido para conferir os bytes de cada versão no histórico.
  const amostra = await page.request.get(urlSegundo);
  assert.equal(amostra.status(), 200);
  const corrigido = Buffer.concat([await amostra.body(), Buffer.from("\n% Invoice corrigida\n")]);
  await selecionarPdf(invoice, "invoice-ajustada.pdf", corrigido);
  await enviar(invoice, "Reenviar PDF", 201);
  const linkV2 = invoice.getByRole("link", { name: /Abrir PDF da versão 2/ });
  const urlCicloAtual = await linkV2.getAttribute("href");

  await selecionar("Carla Exemplo");
  await abrirPedido(pedidoCiclo);
  await escolherDecisao(packing, "APROVADO");
  await registrar(packing, "Confirmar aprovação", 201);
  await page.getByText("1 de 2", { exact: true }).waitFor();
  assert.equal(await situacao(page).textContent(), "Em análise");
  await invoice.getByRole("link", { name: "Ver histórico" }).click();
  const historicoCiclo = new URL(page.url()).pathname;
  const antiga = secao(page, "Rejeição · Versão 1");
  const vigente = secao(page, "Reenvio · Versão 2");
  await antiga.getByText(resultadoInvoice).waitFor();
  assert.equal(await antiga.getByLabel(/Decisão da versão/).count(), 0);
  const abrindoCorrigido = context.waitForEvent("response", {
    predicate: res => new URL(res.url()).pathname === urlCicloAtual, timeout: 10_000,
  });
  await vigente.getByRole("link", { name: /Abrir PDF da versão 2/ }).click();
  assert.equal((await abrindoCorrigido).status(), 200);
  await escolherDecisao(vigente, "APROVADO");
  await registrar(vigente, "Confirmar aprovação", 201);
  await secao(page, "Aprovação · Versão 2").getByText("Aprovado", { exact: true }).waitFor();
  await vigente.getByLabel(/Decisão da versão/).waitFor({ state: "detached" });

  await selecionar("Bruno Exemplo");
  await abrirPedido(pedidoCiclo);
  await page.getByText("2 de 2", { exact: true }).waitFor();
  assert.equal(await situacao(page).textContent(), "Aprovado");
  assert.equal(await invoice.getByRole("button", { name: "Reenviar PDF" }).count(), 0);

  const opcional = secao(page, /Air Waybill/);
  await opcional.getByText(/Opcional · Pendente/).waitFor();
  const campoOpcional = opcional.getByLabel("Selecionar PDF de Air Waybill", { exact: true });
  assert.equal(await campoOpcional.evaluate(campo => campo.required), true);
  await selecionarPdf(opcional, "awb.pdf", pdf);
  await enviar(opcional, "Enviar PDF", 201);
  await opcional.getByText(/Opcional · Em análise/).waitFor();
  assert.equal(await situacao(page).textContent(), "Aprovado");

  await invoice.getByRole("link", { name: "Ver histórico" }).click();
  await antiga.getByText(resultadoInvoice).waitFor();
  await secao(page, "Aprovação · Versão 2").getByText("Aprovado", { exact: true }).waitFor();
  for (const [url, conteudo] of [[urlInicial, pdf], [urlCicloAtual, corrigido]]) {
    const resposta = await page.request.get(url);
    assert.equal(resposta.status(), 200);
    assert.deepEqual(await resposta.body(), conteudo);
  }

  await selecionar("Carla Exemplo");
  await abrirPedido("4500012592");
  const awb = secao(page, /Air Waybill/);
  await escolherDecisao(awb, "APROVADO");
  if (process.env.TEST_EXPIRATION === "1") {
    const cookie = (await context.cookies()).find(c => c.name === "moura_session");
    const restante = cookie.expires * 1000 - Date.now();
    assert.ok(restante > 0 && restante <= 60_000, "Use JWT_EXPIRATION_MINUTES=1 no Compose isolado.");
    await new Promise(resolve => setTimeout(resolve, restante + 200));
  } else {
    await context.clearCookies({ name: "moura_session" });
  }
  await registrar(awb, "Confirmar aprovação", 401);
  await page.waitForURL("**/?sessao=expirada");
  await page.getByText("Sessão inválida ou expirada.", { exact: false }).waitFor();

  if (process.env.MOURA_BROWSER_RESULT) {
    await writeFile(process.env.MOURA_BROWSER_RESULT, JSON.stringify({
      pdfs: [urlInicial, urlSegundo, urlAtual, urlHistorico, urlCicloAtual],
      historico: historicoCiclo,
    }) + "\n");
  }
  console.log("Chrome: rejeição, conflito entre abas, reenvio, aprovação sem motivo, histórico, estado, progresso e sessão conferidos.");
} finally {
  clearTimeout(timeout);
  await browser.close();
}
