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

## Sessão de demonstração

Abra http://localhost:3000, escolha uma identidade fictícia e inicie a sessão.
A página permite recarregar, trocar a identidade ou sair. O Swagger em
http://localhost:8000/docs permite consultar `GET /auth/demo/users`, executar
`POST /auth/demo/login` com `{"categoria":"fornecedor","id":"<id decimal>"}` ou
categoria `aprovador`, e usar **Authorize** para consultar `GET /auth/me`.
Os IDs são strings decimais para preservar todos os valores BIGINT no
navegador. O login direto no Swagger retorna o JWT. Na página, só o servidor
Next.js recebe o corpo dessa resposta.

| Variável | Serviço | Padrão e uso |
| --- | --- | --- |
| `JWT_SECRET_KEY` | backend | Ausente, gera chave aleatória por inicialização. Se definida, use uma chave forte gerada com CSPRNG, por exemplo com `openssl rand -hex 32`. |
| `JWT_EXPIRATION_MINUTES` | backend | 60. Inteiro positivo em minutos. |
| `SESSION_ORIGIN` | frontend | `http://localhost:3000`. Ajuste para a origem pública exata quando mudar host, porta ou esquema. |
| `SESSION_COOKIE_SECURE` | frontend | Desligado para HTTP local. HTTPS sempre ativa `Secure`. Defina `true` para forçar o atributo. |
| `BACKEND_URL` | frontend | `http://backend:8000` no Compose, `http://localhost:8000` em desenvolvimento local. |
| `MAX_UPLOAD_SIZE_BYTES` | backend e frontend | 10485760 (10 MiB). Inteiro positivo em bytes, com o mesmo valor nos dois serviços. |

A inicialização padrão funciona sem `.env`. Mantenha a chave somente no
backend. O POST de sessão exige a origem pública configurada e retorna 403
para origens ausentes ou diferentes. `SameSite=Lax` complementa esse controle
de navegador. Código executado na mesma origem pode fazer essas operações.

## Testes de sessão, consultas e envios

Use um projeto Compose descartável com nome exclusivo e portas livres.
Os testes de consulta usam os dados do seed. A suíte de uploads cria
pedidos de teste próprios e guarda os PDFs em diretórios temporários.
Os testes de concorrência sincronizam duas requisições no ponto da trava
e conferem seus PIDs no PostgreSQL. Os testes de falhas injetam erros na
escrita, no SQL e no retorno do commit.

```bash
docker compose -p moura-fase5-teste up --build -d --wait
docker compose -p moura-fase5-teste cp backend/tests backend:/tmp/fase5-tests
docker compose -p moura-fase5-teste exec -T backend pip install --target /tmp/fase5-deps httpx==0.28.1
docker compose -p moura-fase5-teste exec -T -e PYTHONPATH=/app:/tmp/fase5-deps \
  -e MOURA_TEST_ISOLATED_DB=1 backend python -m unittest discover -s /tmp/fase5-tests -v
node --test frontend/tests/*.test.mjs
```

A suíte Next.js faz requisições HTTP à aplicação completa e verifica
sessão, troca de identidade, isolamento nas páginas e PDFs, versões
históricas, intervalos de bytes e cabeçalhos de cache. Também testa a política
de origem e o limite do upload com corpo transmitido em partes sem
`Content-Length`. Para exercitar a
expiração real, inicie o backend do projeto isolado com validade de um
minuto e execute o teste de sessão:

```bash
JWT_EXPIRATION_MINUTES=1 docker compose -p moura-fase5-teste up -d --wait backend
TEST_EXPIRATION=1 node --test frontend/tests/session.test.mjs
```

Para validar manualmente no navegador, alterne entre os dois fornecedores
e um aprovador. No pedido `4500012589`, confira os quatro obrigatórios
aprovados e a rejeição do AWB opcional. Abra o histórico da Invoice e
visualize os PDFs das versões 1 e 2. O motivo da rejeição aparece na
versão 1. Depois da troca de fornecedor, cole a URL desse pedido e
confirme a mensagem de recurso indisponível. Após reiniciar o backend
com a chave padrão, selecione outra vez a identidade para continuar.

O Swagger permite autorizar as rotas de leitura e de upload com o JWT
emitido por `POST /auth/demo/login`. Uma resposta 500 do endpoint de PDF indica
que o registro autorizado existe, mas o arquivo não pôde ser localizado
com um caminho válido. Use o ID da versão no log para comparar o registro
e o conteúdo de `UPLOAD_DIR` em uma sessão administrativa.

### Fluxo de upload no navegador

Execute a automação em um projeto recém-carregado, depois das suítes acima.
Ela modifica dois pedidos do seed no projeto de teste. O Chrome e a ferramenta
de automação ficam fora das dependências da aplicação.

```bash
npm install --prefix /tmp/moura-browser playwright-core@1.66.1
MOURA_TEST_ISOLATED_DB=1 PLAYWRIGHT_MODULE=/tmp/moura-browser/node_modules/playwright-core \
  CHROME_EXECUTABLE=/usr/bin/google-chrome-stable node frontend/tests/upload.browser.mjs
```

O fluxo seleciona Bruno, envia Invoice e Packing List no pedido
`4500012594` e reenvia a Invoice rejeitada do `4500012590`. Uma segunda
aba verifica o conflito e a atualização do estado. A automação abre o PDF
novo, lê o anterior, troca de fornecedor e de aprovador e verifica o
redirecionamento após perda da sessão.

Para verificar persistência, liste os arquivos com hashes antes e depois de
`docker compose -p moura-fase5-teste restart` e compare as listagens.
Selecione Bruno novamente e abra os PDFs novos e históricos. Com a chave JWT
gerada na inicialização, o cookie anterior recebe 401 nas rotas protegidas.
Ao diagnosticar falha de commit, consulte o histórico no banco antes de
qualquer ação manual sobre o volume.
