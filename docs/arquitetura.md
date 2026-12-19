# Arquitetura

O Docker Compose executa três serviços independentes na mesma rede.

| Serviço | Responsabilidade | Acesso pelo host |
| --- | --- | --- |
| `frontend` | Next.js com App Router, build e servidor de produção | http://localhost:3000 |
| `backend` | FastAPI com Uvicorn, Swagger e verificação SQL via SQLAlchemy e Psycopg 3 | http://localhost:8000/docs |
| `db` | PostgreSQL, com criação inicial do banco e usuário de desenvolvimento | Via rede interna do Compose |

O Compose aguarda o healthcheck do PostgreSQL. No backend, `start.sh` espera
uma conexão SQL por até cerca de 60 segundos, inclusive em reinicializações.
Em seguida, executa `alembic upgrade head`, aplica o seed e inicia o Uvicorn. Qualquer falha na migration
ou no seed encerra o backend antes de servir requisições. O Compose inicia o frontend
quando `/health` confirma a conexão da API com o banco. A página inicial consulta
a API a cada requisição no servidor Next.js. O navegador acessa apenas o
Next.js para renderizar essa página.

```mermaid
flowchart LR
    browser[Navegador]
    subgraph compose[Docker Compose]
        front[frontend]
        api[backend]
        db[db]
        docs[(documentos_data)]
        data[(postgres_data)]
        front -->|Saúde e seleção de identidade| api
        front -->|Consultas e Range com Bearer JWT| api
        api -->|JSON ou streaming de PDF| front
        api -->|Identidade, escopo e caminho registrado| db
        api -->|Leitura do PDF resolvido em UPLOAD_DIR| docs
        db --- data
    end
    browser -->|Páginas e PDF na mesma origem com cookie HttpOnly| front
    front -->|HTML ou streaming de PDF inline| browser
    browser -.->|Swagger ou acesso direto à API| api
```

O volume `postgres_data` mantém os dados em `/var/lib/postgresql/data`.
O volume `documentos_data` é montado privadamente em `/app/uploads`, conforme
o [ADR-003](decisoes/003-armazenamento-pdfs.md).

## Identificação e autorização

A página inicial é renderizada por requisição, conforme o ADR-004. O Next.js
carrega a seleção e a identidade atual no servidor. Os formulários enviam
`POST /session/login` e `POST /session/logout` ao Next.js. A comunicação do
BFF com a API usa o endereço interno e o Bearer recuperado do cookie.

| Módulo | Responsabilidade |
| --- | --- |
| `backend/app/security.py` | Configuração, emissão e validação de JWT |
| `backend/app/auth.py` | Seleção, identidade atual e dependência HTTPBearer |
| `backend/app/authorization.py` | Roles e consultas SQL com escopo de acesso |
| `backend/app/consultas.py` e `consulta_schemas.py` | Consultas de pedidos, documentos e versões, com contratos Pydantic |
| `backend/app/pdfs.py` | Validação do caminho privado e entrega da versão autorizada |
| `frontend/src/server/` | Cliente interno da API, cookie e validação de origem |
| `frontend/src/app/session/` | Início e encerramento de sessão |
| `backend/app/models.py`, `migrations/` e `seed.py` | Modelagem e carga de demonstração existentes |

Veja o [ADR-006](decisoes/006-identificacao-e-gerenciamento-de-sessao.md) e o
[ADR-007](decisoes/007-autorizacao-e-isolamento-fornecedores.md).

## Contratos de leitura

Todos os endpoints de leitura exigem JWT e aceitam fornecedores e aprovadores.
Identificadores BIGINT e `tamanho_bytes` são strings decimais. O número do
pedido é textual. Datas e horários usam ISO 8601. Os caminhos de
armazenamento ficam no backend. Os esquemas estão no Swagger
(`/docs`) e em `/openapi.json`.

| Endpoint | Contrato |
| --- | --- |
| `GET /pedidos` | Array de `n_pedido`, `fornecedor`, `pais_origem`, `modal`, `data` e `estado`, ordenado por `n_pedido` em ordem crescente. Uma consulta sem pedidos retorna `[]`. |
| `GET /pedidos/{n_pedido}` | Campos da listagem, `documentos` e `progresso_obrigatorio` com `total` e `aprovados`. |
| `GET /documentos/{id}/versoes` | Array de versões da maior para a menor, com `atual`, `estado` e `decisao`. Um documento existente sem versões retorna `[]`. |
| `GET /documentos/versoes/{id}/pdf` | `application/pdf` inline, com suporte nativo a intervalos de bytes. |

Cada documento inclui `id`, `codigo`, `nome`, `obrigatorio`, `estado`,
`versao_atual` e `decisao_atual`. O resumo da versão inclui `id`,
`numero_versao`, `nome_arquivo`, `tamanho_bytes`, `enviado_em` e `autor`.
A decisão inclui `resultado`, `motivo`, `aprovador` e `decidido_em`.
Ausência de versão, decisão ou motivo é representada por `null` no campo
correspondente.

A autorização aplica o vínculo atual com a empresa no SQL, seguindo
pedido, documento e versão. O detalhe seleciona a maior versão de cada
documento na própria consulta. Junções carregam autores, aprovadores,
fornecedor e país sem consultas por linha. O histórico carrega todas
as versões com suas decisões. O backend calcula a obrigatoriedade e
o estado documental pelas funções de domínio. O estado geral vem da coluna
persistida e o progresso conta somente documentos obrigatórios aprovados.

Credencial ausente, inválida ou expirada recebe 401. Recurso inexistente
ou pertencente a outra empresa recebe o mesmo 404. Falhas de disponibilidade
do banco recebem 503.

## Páginas e BFF

| Rota Next.js | Responsabilidade |
| --- | --- |
| `/` | Seleção de identidade, sessão, acesso aos pedidos e diagnóstico da API |
| `/pedidos` | Listagem dos pedidos da identidade atual |
| `/pedidos/{n_pedido}` | Informações gerais, progresso e situação de cada documento |
| `/pedidos/{n_pedido}/documentos/{id}` | Histórico do documento associado ao pedido, incluindo versões rejeitadas |
| `/documentos/versoes/{id}/pdf` | Rota explícita para entrega protegida de PDF pelo servidor Next.js |

O BFF recupera o cookie HttpOnly e usa o JWT em chamadas de servidor para
servidor ao FastAPI. As páginas renderizam por requisição. Chamadas
autenticadas usam `no-store`, e páginas protegidas e respostas de PDF
incluem `Cache-Control` que impede armazenamento compartilhado. A
navegação de pedidos usa links com uma nova requisição de página para
cada destino.

### Entrega protegida de PDFs

1. O navegador abre a rota Next.js informando somente o ID da versão.
2. O BFF chama a rota específica da API com Bearer JWT e encaminha
   `Range` e `If-Range`, quando presentes.
3. O FastAPI revalida a identidade e autoriza a versão pela associação
   com seu pedido. Recupera o caminho relativo registrado no banco.
4. O backend resolve o caminho e os links simbólicos a partir de
   `UPLOAD_DIR`. Exige um arquivo regular dentro dessa raiz.
5. A API transmite o arquivo com `FileResponse`. O BFF encaminha o stream
   e os cabeçalhos de conteúdo e de intervalos, preservando a situação HTTP.
   O visualizador nativo recebe `Content-Disposition: inline` com o nome codificado.

O volume é privado ao backend. Caminho inválido e arquivo ausente
geram HTTP 500 com a mensagem pública **PDF indisponível**. O log
registra o ID da versão e a classe da falha para diagnóstico. Uma
consulta preserva os registros e arquivos mesmo quando há inconsistência.
