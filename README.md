# Case Técnico Moura

Protótipo de gestão de documentos comerciais e logísticos associados a
pedidos de compra, desenvolvido para o teste técnico da Moura.

A Fase 1 disponibiliza PostgreSQL, uma API FastAPI com Swagger e uma página
Next.js que exibe o estado da comunicação com a API e o banco. A API usa
Python, Uvicorn, SQLAlchemy e Psycopg 3. O frontend usa React e TypeScript.

## Execução local

Com Docker e Docker Compose instalados, execute na raiz:

```bash
docker compose up --build
```

O Compose fornece as credenciais fictícias de desenvolvimento por padrão.

| Recurso | URL |
| --- | --- |
| Página inicial | http://localhost:3000 |
| Saúde da API e do banco | http://localhost:8000/health |
| Swagger | http://localhost:8000/docs |
| OpenAPI | http://localhost:8000/openapi.json |

A Fase 2 está reservada à modelagem física do banco, às migrations e aos dados
iniciais. O fluxo de pedidos e documentos será implementado em etapas posteriores.

Veja a [arquitetura](docs/arquitetura.md), o [guia de desenvolvimento](docs/desenvolvedores.md)
e as [regras de negócio](docs/requisitos.md).
