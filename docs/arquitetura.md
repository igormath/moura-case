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
        front -->|Saúde, seleção e Bearer| api
        api -->|PostgreSQL db:5432| db
        api --- docs
        db --- data
    end
    browser -->|HTTP localhost:3000| front
    browser -->|HTTP localhost:8000| api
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
| `frontend/src/server/` | Cliente interno da API, cookie e validação de origem |
| `frontend/src/app/session/` | Início e encerramento de sessão |
| `backend/app/models.py`, `migrations/` e `seed.py` | Modelagem e carga de demonstração existentes |

Veja o [ADR-006](decisoes/006-identificacao-e-gerenciamento-de-sessao.md) e o
[ADR-007](decisoes/007-autorizacao-e-isolamento-fornecedores.md).
