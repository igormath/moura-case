# Desenvolvimento e diagnóstico

Com Docker e Docker Compose instalados, execute na raiz:

```bash
docker compose up --build
```

O Compose fornece valores fictícios por padrão. Para personalizar banco,
usuário ou senha antes da primeira inicialização, use as variáveis de
`.env.example` no ambiente ou em um `.env` local. O PostgreSQL só usa esses
valores para criar o banco e o usuário quando inicializa um volume vazio.

Após editar o código, execute novamente `docker compose up --build`.
O frontend usa build e start de produção. Para trabalhar apenas no frontend
com recarga automática, execute `npm ci` e `npm run dev` em `frontend/`, com
Node.js 22 e a API acessível em `http://localhost:8000`. Libere a porta 3000
com `docker compose stop frontend` se o frontend do Compose estiver ativo.

## Diagnóstico

```bash
docker compose config --quiet
docker compose ps
docker compose logs db backend frontend
curl -i http://localhost:8000/health
curl -f http://localhost:8000/openapi.json
curl -f http://localhost:3000/
```

O endpoint `/health` executa `SELECT 1` e responde HTTP 200 com
`{"status":"ok","database":"ok"}`. Uma falha SQL retorna HTTP 503.
A documentação interativa fica em http://localhost:8000/docs.

Use `docker compose restart` para reiniciar e `docker compose down` para
encerrar. Ambos preservam os volumes nomeados.
