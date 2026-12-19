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
  console.error("O fluxo do navegador excedeu 90 segundos.");
  void browser.close();
}, 90_000);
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
  await invoice.getByText("Aguarda decisão.").waitFor();
  await invoice.getByText("Versão atual 1").waitFor();
  const urlInicial = await invoice.getByRole("link", { name: /Abrir PDF da versão 1/ }).getAttribute("href");
  assert.equal(await situacao(page).textContent(), "Pendente");
  console.log("Primeiro envio e atualização do pedido conferidos.");

  await enviar(atrasado, "Enviar PDF", 409, outraAba);
  await atrasado.getByRole("alert").getByText("O estado atual do documento não permite um novo envio.").waitFor();
  await atrasado.getByText("Aguarda decisão.").waitFor();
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
  await page.getByRole("heading", { name: "Versão 2 · Atual" }).waitFor();
  await page.getByRole("heading", { name: "Versão 1 · Anterior" }).waitFor();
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

  if (process.env.MOURA_BROWSER_RESULT) {
    await writeFile(process.env.MOURA_BROWSER_RESULT, JSON.stringify({
      pdfs: [urlInicial, urlSegundo, urlAtual, urlHistorico],
    }) + "\n");
  }
  console.log("Chrome: seleção, upload inicial, envio em andamento, conflito, reenvio, histórico, PDF, estados, isolamento, leitura de aprovador e sessão inválida.");
} finally {
  clearTimeout(timeout);
  await browser.close();
}
