# Arquitetura

O Docker Compose executa três serviços independentes na mesma rede.

| Serviço | Responsabilidade | Acesso pelo host |
| --- | --- | --- |
| `frontend` | Next.js com App Router, build e servidor de produção | http://localhost:3000 |
| `backend` | FastAPI com Uvicorn, Swagger e verificação SQL via SQLAlchemy e Psycopg 3 | http://localhost:8000/docs |
| `db` | PostgreSQL, com criação inicial do banco e usuário de desenvolvimento | Via rede interna do Compose |

A inicialização aguarda o PostgreSQL aceitar conexões TCP e depois aguarda
a API responder com sucesso a uma consulta SQL. A página inicial consulta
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
        front -->|HTTP backend:8000/health| api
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

## Estrutura da Fase 1

```text
.
├── .env.example
├── .gitignore
├── README.md
├── docker-compose.yml
├── backend/
│   ├── .dockerignore
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── database.py
│       └── main.py
├── frontend/
│   ├── .dockerignore
│   ├── Dockerfile
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   └── src/app/
│       ├── layout.tsx
│       └── page.tsx
└── docs/
    ├── arquitetura.md
    ├── desenvolvedores.md
    └── decisoes/
```
