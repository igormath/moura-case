import assert from "node:assert/strict";
import { test } from "node:test";

const frontend = process.env.TEST_FRONTEND_URL ?? "http://localhost:3000";
const api = process.env.TEST_API_URL ?? "http://localhost:8000";
const origin = new URL(frontend).origin;

function post(action, requestOrigin, identity, cookie) {
  const headers = {};
  if (requestOrigin) headers.Origin = requestOrigin;
  if (cookie) headers.Cookie = cookie;
  return fetch(frontend + "/session/" + action, {
    method: "POST",
    headers,
    redirect: "manual",
    body: identity ? new URLSearchParams({ identidade: identity }) : undefined,
  });
}

async function page(cookie) {
  const response = await fetch(frontend, { headers: cookie ? { Cookie: cookie } : {} });
  assert.equal(response.status, 200);
  assert.match(response.headers.get("cache-control"), /no-store/);
  const html = await response.text();
  if (cookie) assert.ok(!html.includes(cookie.split("=")[1]));
  return html;
}

function escapeRegex(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

test("formulário, sessão, troca, recarga, logout e expiração", async () => {
  const users = await (await fetch(api + "/auth/demo/users")).json();
  const supplier = users.find((user) => user.categoria === "fornecedor");
  const reviewer = users.find((user) => user.categoria === "aprovador");
  const responsePage = await page();
  assert.match(responsePage, /<form action="\/session\/login" method="post">/);
  assert.match(responsePage, /Nenhuma sessão ativa/);
  assert.match(responsePage, new RegExp('value="fornecedor:' + supplier.id + '"'));
  assert.match(responsePage, new RegExp(escapeRegex(supplier.fornecedor)));

  const select = async (user, previousCookie) => {
    const response = await post("login", origin, user.categoria + ":" + user.id, previousCookie);
    assert.equal(response.status, 303);
    assert.equal(response.headers.get("location"), "/");
    assert.match(response.headers.get("cache-control"), /no-store/);
    assert.equal(await response.text(), "");
    const cookie = response.headers.get("set-cookie");
    assert.match(cookie, /^moura_session=/);
    assert.match(cookie, /; HttpOnly/i);
    assert.match(cookie, /; SameSite=lax/i);
    assert.match(cookie, /; Path=\/(;|$)/i);
    assert.doesNotMatch(cookie, /; Domain=/i);
    assert.equal(/; Secure(;|$)/i.test(cookie), new URL(frontend).protocol === "https:" ||
      process.env.TEST_COOKIE_SECURE === "true");
    const pair = cookie.split(";")[0];
    const token = pair.split("=")[1];
    const expiry = JSON.parse(Buffer.from(token.split(".")[1], "base64url")).exp;
    assert.equal(Date.parse(/Expires=([^;]+)/i.exec(cookie)[1]), expiry * 1000);
    return { pair, token, expiry };
  };

  const first = await select(supplier);
  for (let reload = 0; reload < 2; reload++) {
    assert.match(await page(first.pair), new RegExp("<strong>" + escapeRegex(supplier.nome) + "</strong>"));
  }
  const second = await select(reviewer, first.pair);
  assert.notEqual(second.token, first.token);
  assert.match(await page(second.pair), new RegExp("<strong>" + escapeRegex(reviewer.nome) + "</strong>"));
  assert.match(await page(second.pair), / · (?:<!-- -->)?Aprovador Moura/);

  for (const action of ["login", "logout"]) {
    for (const badOrigin of [null, "https://example.test", "null"]) {
      const denied = await post(action, badOrigin, "fornecedor:" + supplier.id, second.pair);
      assert.equal(denied.status, 403);
      assert.equal(denied.headers.get("set-cookie"), null);
    }
    assert.equal((await fetch(frontend + "/session/" + action)).status, 405);
  }

  const logout = await post("logout", origin, null, second.pair);
  assert.equal(logout.status, 303);
  assert.match(logout.headers.get("set-cookie"), /^moura_session=;.*Expires=Thu, 01 Jan 1970/i);
  assert.match(await page(), /Nenhuma sessão ativa/);
  assert.match(await page("moura_session=invalido"), /Sessão inválida ou expirada/);

  if (process.env.TEST_EXPIRATION === "1") {
    const remaining = second.expiry * 1000 - Date.now();
    assert.ok(remaining <= 60_000, "Use JWT_EXPIRATION_MINUTES=1 no projeto isolado.");
    await new Promise((resolve) => setTimeout(resolve, Math.max(0, remaining) + 100));
    assert.match(await page(second.pair), /Sessão inválida ou expirada/);
  }
});
