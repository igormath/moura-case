import assert from "node:assert/strict";
import { test } from "node:test";

const frontend = process.env.TEST_FRONTEND_URL ?? "http://localhost:3000";
const api = process.env.TEST_API_URL ?? "http://localhost:8000";

async function escolher(user, previousCookie) {
  const response = await fetch(frontend + "/session/login", {
    method: "POST",
    redirect: "manual",
    headers: { Origin: new URL(frontend).origin, ...(previousCookie && { Cookie: previousCookie }) },
    body: new URLSearchParams({ identidade: user.categoria + ":" + user.id }),
  });
  assert.equal(response.status, 303);
  assert.match(response.headers.get("set-cookie"), /; HttpOnly/i);
  return response.headers.get("set-cookie").split(";")[0];
}

function requisitar(path, cookie, headers) {
  return fetch(frontend + path, {
    headers: { ...(cookie && { Cookie: cookie }), ...headers },
    redirect: "manual",
  });
}

async function html(path, cookie, status = 200) {
  const response = await requisitar(path, cookie);
  assert.equal(response.status, status, path);
  assert.match(response.headers.get("cache-control"), /no-store/);
  const body = await response.text();
  assert.ok(!body.includes(cookie.slice(cookie.indexOf("=") + 1)));
  assert.doesNotMatch(body, /http:\/\/backend:8000|caminho_arquivo/);
  return body.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi, "").replace(/<!--.*?-->/g, "");
}

test("consultas e PDFs pelo Next.js com alternância de identidades", async () => {
  const users = await (await fetch(api + "/auth/demo/users")).json();
  const [primeiro, segundo] = users.filter((user) => user.categoria === "fornecedor");
  const aprovador = users.find((user) => user.categoria === "aprovador");
  const cookieA = await escolher(primeiro);
  const cookieB = await escolher(segundo, cookieA);
  const cookieAprovador = await escolher(aprovador, cookieB);
  const [listaA, listaB, listaAprovador, novaListaA] = await Promise.all(
    [cookieA, cookieB, cookieAprovador, cookieA].map((cookie) => html("/pedidos", cookie)),
  );
  for (const pedido of ["4500012589", "4500012591", "4500012593"]) {
    assert.match(listaA, new RegExp(pedido));
    assert.match(novaListaA, new RegExp(pedido));
    assert.doesNotMatch(listaB, new RegExp(pedido));
    assert.match(listaAprovador, new RegExp(pedido));
  }
  for (const pedido of ["4500012590", "4500012592", "4500012594"]) {
    assert.match(listaB, new RegExp(pedido));
    assert.doesNotMatch(listaA, new RegExp(pedido));
    assert.match(listaAprovador, new RegExp(pedido));
  }

  const pedido = "/pedidos/4500012589";
  const detalhe = await html(pedido, cookieA);
  assert.match(detalhe, /4 de 4/);
  assert.match(detalhe, /Opcional.*Rejeitado/);
  await html(pedido, cookieB, 404);
  assert.match(await html("/pedidos/4500012590", cookieAprovador), /Rejeitado/);
  assert.match(await html("/pedidos/4500012591", cookieAprovador), /Em análise/);
  assert.match(await html("/pedidos/4500012594", cookieAprovador), /Pendente/);

  const historias = [...detalhe.matchAll(/href="(\/pedidos\/4500012589\/documentos\/\d+)"/g)];
  const paginas = await Promise.all(historias.map(async ([, path]) => ({ path, body: await html(path, cookieA) })));
  const invoice = paginas.find(({ body }) => /invoice_v1\.pdf/.test(body));
  assert.ok(invoice);
  const historico = invoice.body.replaceAll("<!-- -->", "");
  assert.match(historico, /Versão 2.*Versão vigente/);
  assert.match(historico, /Versão 1.*Versão anterior/);
  assert.match(invoice.body, /Dados divergentes no documento fictício\./);
  await html(invoice.path, cookieB, 404);

  const pdfs = [...invoice.body.matchAll(/href="(\/documentos\/versoes\/\d+\/pdf)"/g)];
  assert.equal(pdfs.length, 4);
  const caminhos = new Set(pdfs.map(([, path]) => path));
  assert.equal(caminhos.size, 2);
  assert.deepEqual(
    [...historico.matchAll(/<h2[^>]*>([^<]+)<\/h2>/g)].map(([, titulo]) => titulo),
    ["Aprovação · Versão 2", "Reenvio · Versão 2", "Rejeição · Versão 1", "Envio inicial · Versão 1"],
  );
  for (const path of caminhos) {
    for (const cookie of [cookieA, cookieAprovador]) {
      const pdf = await requisitar(path, cookie);
      assert.equal(pdf.status, 200);
      assert.equal(pdf.headers.get("content-type"), "application/pdf");
      assert.match(pdf.headers.get("content-disposition"), /^inline/);
      assert.match(pdf.headers.get("cache-control"), /private, no-store/);
      assert.match(await pdf.text(), /^%PDF-/);
    }
    const parcial = await requisitar(path, cookieA, { Range: "bytes=0-7" });
    assert.equal(parcial.status, 206);
    assert.match(parcial.headers.get("content-range"), /^bytes 0-7\//);
    assert.equal(await parcial.text(), "%PDF-1.4");
    const fora = await requisitar(path, cookieB);
    assert.equal(fora.status, 404);
    assert.match(fora.headers.get("cache-control"), /no-store/);
    const ausente = await requisitar(path);
    assert.equal(ausente.status, 401);
    const invalido = await requisitar(path, "moura_session=invalido");
    assert.equal(invalido.status, 401);
    assert.equal(invalido.headers.get("www-authenticate"), "Bearer");
  }

  const invalida = await requisitar(pedido, "moura_session=invalido");
  assert.equal(invalida.status, 307);
  assert.match(invalida.headers.get("location"), /sessao=expirada/);
  const logout = await fetch(frontend + "/session/logout", {
    method: "POST", headers: { Origin: new URL(frontend).origin, Cookie: cookieA }, redirect: "manual",
  });
  assert.equal(logout.status, 303);
  assert.match(logout.headers.get("set-cookie"), /^moura_session=;/);
  assert.equal((await requisitar(pedido)).status, 307);
});
