# Case Técnico Moura

Protótipo de gestão de documentos comerciais e logísticos associados a
pedidos de compra, desenvolvido para o teste técnico da Moura.

A Fase 2 disponibiliza PostgreSQL com o schema do domínio e dados fictícios,
uma API FastAPI com Swagger e uma página Next.js que exibe a saúde da API
e do banco. O fluxo de pedidos e documentos será implementado em etapas posteriores.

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

## Dados de demonstração

A primeira inicialização aplica a migration e carrega dois fornecedores, dois
usuários fornecedores, dois aprovadores, 13 países e cinco tipos documentais.
Os seis pedidos têm cinco documentos lógicos cada, com 17 versões e 14 decisões
no total. As identidades fictícias do seed estão disponíveis no banco para
demonstrações futuras.

| Pedido | Origem | Modal | Situação geral | Cenário |
| --- | --- | --- | --- | --- |
| 4500012589 | Argentina | MARITIMO | APROVADO | Invoice rejeitada e depois aprovada. AWB opcional rejeitado. |
| 4500012590 | Estados Unidos | MARITIMO | REJEITADO | Invoice rejeitada, Packing List pendente e BL em análise. |
| 4500012591 | Argentina | AEREO | EM_ANALISE | AWB reenviado e ainda em análise. |
| 4500012592 | Estados Unidos | AEREO | PENDENTE | AWB em análise e documentos obrigatórios pendentes. |
| 4500012593 | Argentina | RODOVIARIO | APROVADO | Todos os obrigatórios aprovados. |
| 4500012594 | Estados Unidos | RODOVIARIO | PENDENTE | Aguarda os primeiros envios. |

O pedido de referência é o **4500012589**, de **Fornecedor Exemplo Ltd.**,
datado de **10/11/2026**. A situação geral considera somente os documentos
obrigatórios, na ordem REJEITADO, PENDENTE, EM_ANALISE e APROVADO.

Cada reenvio ganha um registro de versão e um PDF próprios. A decisão fica
ligada à versão analisada. O banco guarda os caminhos relativos dos PDFs,
e o volume privado `documentos_data` mantém os arquivos. Em produção,
um serviço de armazenamento de objetos poderia assumir essa função.

Veja a [arquitetura](docs/arquitetura.md), o [guia de desenvolvimento](docs/desenvolvedores.md)
e as [regras de negócio](docs/requisitos.md).
