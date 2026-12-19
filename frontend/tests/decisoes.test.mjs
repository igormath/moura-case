import assert from "node:assert/strict";
import { test } from "node:test";

const frontend = process.env.TEST_FRONTEND_URL ?? "http://localhost:3000";
const api = process.env.TEST_API_URL ?? "http://localhost:8000";
const origin = new URL(frontend).origin;

async function entrar(identidade) {
  const resposta = await fetch(frontend + "/session/login", {
    method: "POST", redirect: "manual", headers: { Origin: origin },
    body: new URLSearchParams({ identidade: identidade.categoria + ":" + identidade.id }),
  });
  assert.equal(resposta.status, 303);
  const cookie = resposta.headers.get("set-cookie");
  assert.match(cookie, /; HttpOnly/i);
  return cookie.split(";")[0];
}

test("BFF de decisões valida origem e sessão e preserva os códigos da API", async () => {
  const identidades = await (await fetch(api + "/auth/demo/users")).json();
  const fornecedor = await entrar(identidades.find(u => u.categoria === "fornecedor"));
  const aprovador = await entrar(identidades.find(u => u.categoria === "aprovador"));
  const token = aprovador.split("=")[1];
  const pedido = await (await fetch(api + "/pedidos/4500012589", {
    headers: { Authorization: "Bearer " + token },
  })).json();
  const versao = pedido.documentos.find(doc => doc.codigo === "INVOICE").versao_atual.id;

  const post = (headers, dados = { resultado: "APROVADO" }, id = versao) => fetch(
    frontend + `/documentos/versoes/${id}/decisao`, {
      method: "POST", headers: { "Content-Type": "application/json", ...headers },
      body: JSON.stringify(dados),
    },
  );

  for (const headers of [
    { Cookie: aprovador }, { Cookie: aprovador, Origin: "https://outra.example" },
    { Cookie: aprovador, Origin: "null" },
  ]) {
    const resposta = await post(headers);
    assert.equal(resposta.status, 403);
    assert.match(resposta.headers.get("cache-control"), /no-store/);
  }
  assert.equal((await post({ Origin: origin })).status, 401);
  const invalida = await post({ Origin: origin, Cookie: "moura_session=invalida" });
  assert.equal(invalida.status, 401);
  assert.equal(invalida.headers.get("www-authenticate"), "Bearer");
  assert.equal((await post({ Origin: origin, Cookie: fornecedor })).status, 403);
  const autorizada = { Origin: origin, Cookie: aprovador };
  assert.equal((await post(autorizada, { resultado: "REJEITADO" })).status, 422);
  assert.equal((await post(autorizada, undefined, "9223372036854775807")).status, 404);
  const conflito = await post(autorizada);
  assert.equal(conflito.status, 409);
  assert.match(conflito.headers.get("cache-control"), /no-store/);
  assert.doesNotMatch(await conflito.text(), new RegExp(token));
});
