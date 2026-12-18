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

## Estrutura da Fase 2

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
│   ├── alembic.ini
│   ├── migrations/
│   ├── start.sh
│   └── app/
│       ├── database.py
│       ├── domain.py
│       ├── main.py
│       ├── models.py
│       ├── seed.py
│       ├── seed_metadata.py
│       └── seed_pdf.py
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
