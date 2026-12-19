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

## Testes de sessão, consultas, envios e decisões

Use um projeto Compose descartável com nome exclusivo e portas livres.
Os testes de consulta usam os dados do seed. As suítes de uploads e decisões criam
pedidos de teste próprios e guardam os PDFs em diretórios temporários.
Os testes de concorrência sincronizam duas requisições no ponto da trava
e conferem seus PIDs no PostgreSQL. O teste de leitura do detalhe também
usa conexões independentes e confirma uma decisão enquanto a consulta
está em andamento. Os testes de falhas injetam erros na
escrita, no SQL e no retorno do commit. Os testes de decisões incluem a
reversão da inserção quando a atualização de estado do pedido falha.

```bash
docker compose -p moura-fase6-teste up --build -d --wait
docker compose -p moura-fase6-teste cp backend/tests backend:/tmp/fase6-tests
docker compose -p moura-fase6-teste exec -T backend pip install --target /tmp/fase6-deps httpx==0.28.1
docker compose -p moura-fase6-teste exec -T -e PYTHONPATH=/app:/tmp/fase6-deps \
  -e MOURA_TEST_ISOLATED_DB=1 backend python -m unittest discover -s /tmp/fase6-tests -v
node --test frontend/tests/*.test.mjs
```

A suíte Next.js faz requisições HTTP à aplicação completa e verifica
sessão, troca de identidade, isolamento nas páginas e PDFs, versões
históricas, intervalos de bytes e cabeçalhos de cache. Também testa a política
de origem nas decisões e nos envios, além do limite de uploads transmitidos sem
`Content-Length`. Para exercitar a
expiração real, inicie o backend do projeto isolado com validade de um
minuto e execute o teste de sessão:

```bash
JWT_EXPIRATION_MINUTES=1 docker compose -p moura-fase6-teste up -d --wait backend
TEST_EXPIRATION=1 node --test frontend/tests/session.test.mjs
```

Para validar manualmente no navegador, alterne entre os dois fornecedores
e um aprovador. No pedido `4500012589`, confira os quatro obrigatórios
aprovados e a rejeição do AWB opcional. Abra o histórico da Invoice e
visualize os PDFs das versões 1 e 2. O motivo da rejeição aparece na
versão 1. Depois da troca de fornecedor, cole a URL desse pedido e
confirme a mensagem de recurso indisponível. Após reiniciar o backend
com a chave padrão, selecione outra vez a identidade para continuar.

O Swagger permite autorizar as rotas de leitura, upload e decisão com o JWT
emitido por `POST /auth/demo/login`. Uma resposta 500 do endpoint de PDF indica
que o registro autorizado existe, mas o arquivo não pôde ser localizado
com um caminho válido. Use o ID da versão no log para comparar o registro
e o conteúdo de `UPLOAD_DIR` em uma sessão administrativa.

### Ciclo documental no navegador

Execute a automação em um projeto recém-carregado, depois das suítes acima.
Ela modifica dois pedidos do seed no projeto de teste. O Chrome e a ferramenta
de automação ficam fora das dependências da aplicação.

```bash
npm install --prefix /tmp/moura-browser playwright-core@1.66.1
MOURA_TEST_ISOLATED_DB=1 PLAYWRIGHT_MODULE=/tmp/moura-browser/node_modules/playwright-core \
  MOURA_BROWSER_RESULT=/tmp/moura-fase6-browser.json \
  CHROME_EXECUTABLE=/usr/bin/google-chrome-stable node frontend/tests/upload.browser.mjs
```

O teste mantém o fluxo da Fase 5. No pedido `4500012594`, Carla rejeita a
Invoice e uma segunda aba recebe o conflito. Bruno consulta o motivo e
reenvia o PDF. Carla aprova a Packing List e a Invoice corrigida.
Ao final, verifica o progresso, o histórico e os bytes dos dois PDFs da
Invoice. O teste envia um AWB opcional e confirma que o pedido continua
aprovado. Também verifica o redirecionamento após perder a sessão.
Para exercitar a expiração real no navegador, execute o mesmo comando com
`TEST_EXPIRATION=1` e com o backend do projeto descartável já iniciado com
`JWT_EXPIRATION_MINUTES=1`.

### Persistência após reiniciar

O arquivo indicado em `MOURA_BROWSER_RESULT` lista as rotas dos PDFs e a
página do histórico produzido pelo fluxo. No projeto isolado, compare as
listagens com hashes de `/app/uploads` antes e depois de
`docker compose -p moura-fase6-teste restart`. Selecione Bruno novamente,
confira o pedido `4500012594` aprovado com dois obrigatórios e abra o
histórico da Invoice. Compare os autores, horários e motivos das duas
decisões, além dos PDFs originais e novos. Na configuração padrão o
backend gera outra chave JWT ao reiniciar, portanto a sessão anterior
recebe 401.

Ao diagnosticar um resultado de commit incerto, consulte o histórico antes
de repetir um POST ou atuar manualmente sobre o volume.
