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

## Migrations e dados fictícios

O backend aplica `alembic upgrade head` e roda `python -m app.seed` antes
de iniciar a API. Para verificar a revisão, comparar os models com o banco e
reexecutar o seed em uma instância em execução:

```bash
docker compose exec backend alembic current
docker compose exec backend alembic check
docker compose exec backend python -m app.seed
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

No `psql`, use `\dt` para listar as tabelas e `\d versoes_documento` para
inspecionar constraints e índices. Para conferir os cenários e os caminhos:

```sql
SELECT n_pedido, modal, estado FROM pedidos_compra ORDER BY n_pedido;
SELECT caminho_arquivo, tamanho_bytes FROM versoes_documento ORDER BY caminho_arquivo;
```

Os caminhos são relativos a `UPLOAD_DIR` no backend. Novas mudanças
estruturais devem usar uma revisão Alembic versionada. Para gerar um
rascunho no checkout, execute `alembic revision --autogenerate -m "descrição"`
em `backend/`, com as dependências e as variáveis `POSTGRES_*` configuradas
para um banco de desenvolvimento na revisão anterior. Revise o SQL antes de aplicar.

Para validar do zero, use um nome de projeto exclusivo via
`COMPOSE_PROJECT_NAME` e deixe livres as portas 3000 e 8000. O nome
separa os volumes e a rede. Execute downgrades apenas em outro banco
descartável, com a API fora do teste. A reversão remove tabelas e ENUMs
e o volume de PDFs deve ser tratado separadamente.
