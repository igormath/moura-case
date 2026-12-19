import assert from "node:assert/strict";
import { test } from "node:test";

const frontend = process.env.TEST_FRONTEND_URL ?? "http://localhost:3000";
const api = process.env.TEST_API_URL ?? "http://localhost:8000";
const origin = new URL(frontend).origin;
const limite = Number(process.env.MAX_UPLOAD_SIZE_BYTES ?? 10485760);
const boundary = "moura-teste-upload";
const contentType = "multipart/form-data; boundary=" + boundary;
const inicio = Buffer.from(
  "--" + boundary + '\r\nContent-Disposition: form-data; name="arquivo"; filename="limite.pdf"\r\n' +
  "Content-Type: application/pdf\r\n\r\n",
);
const fim = Buffer.from("\r\n--" + boundary + "--\r\n");

function corpoEmPartes(tamanho) {
  return (async function* () {
    yield inicio;
    const bloco = Buffer.alloc(64 * 1024, "x");
    for (let restante = tamanho; restante > 0; restante -= bloco.length) {
      yield bloco.subarray(0, restante);
    }
    yield fim;
  })();
}

async function entrar(identidade) {
  const resposta = await fetch(frontend + "/session/login", {
    method: "POST", redirect: "manual", headers: { Origin: origin },
    body: new URLSearchParams({ identidade: identidade.categoria + ":" + identidade.id }),
  });
  assert.equal(resposta.status, 303);
  return resposta.headers.get("set-cookie").split(";")[0];
}

test("rota explícita valida a origem e a sessão e limita multipart transmitido em partes", async () => {
  const identidades = await (await fetch(api + "/auth/demo/users")).json();
  const fornecedor = identidades.find((u) => u.categoria === "fornecedor");
  const aprovador = identidades.find((u) => u.categoria === "aprovador");
  const cookie = await entrar(fornecedor);
  const cookieAprovador = await entrar(aprovador);
  const token = cookie.slice(cookie.indexOf("=") + 1);
  const pedido = await (await fetch(api + "/pedidos/4500012589", {
    headers: { Authorization: "Bearer " + token },
  })).json();
  const doc = pedido.documentos.find((doc) => doc.codigo === "AWB");
  const rota = "/documentos/" + doc.id + "/versoes";
  const post = (headers, tamanho = 10) => fetch(frontend + rota, {
    method: "POST", headers: { "Content-Type": contentType, ...headers },
    body: corpoEmPartes(tamanho), duplex: "half",
  });

  for (const headers of [{ Cookie: cookie }, { Cookie: cookie, Origin: "https://outra.example" }]) {
    const resposta = await post(headers);
    assert.equal(resposta.status, 403);
    assert.match(resposta.headers.get("cache-control"), /no-store/);
  }
  assert.equal((await post({ Origin: origin })).status, 401);
  assert.equal((await post({ Origin: origin, Cookie: "moura_session=invalida" })).status, 401);
  assert.equal((await post({ Origin: origin, Cookie: cookieAprovador })).status, 403);
  assert.equal((await post({ Origin: origin, Cookie: cookie })).status, 422);
  const resposta = await post({ Origin: origin, Cookie: cookie }, limite + 64 * 1024 + 1);
  assert.equal(resposta.status, 413);
  assert.match(resposta.headers.get("cache-control"), /no-store/);
  await resposta.text();

  if (process.env.TEST_BACKEND_LIMITE_MAIOR === "1") {
    const direto = await fetch(api + rota, {
      method: "POST", headers: { Authorization: "Bearer " + token, "Content-Type": contentType },
      body: corpoEmPartes(limite + 64 * 1024 + 1), duplex: "half",
    });
    // O backend configurado com limite superior recebe o corpo e rejeita o conteúdo fictício.
    assert.equal(direto.status, 422);
    await direto.text();
  }
});
