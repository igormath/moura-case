# Case Técnico Moura

Protótipo de gestão de documentos comerciais e logísticos associados a
pedidos de compra, desenvolvido para o teste técnico da Moura.

A Fase 4 disponibiliza consulta de pedidos, progresso dos documentos
obrigatórios, histórico de versões e decisões e visualização protegida de PDFs.
Selecione uma identidade fictícia no portal e abra **Consultar pedidos**.
Fornecedores veem os pedidos de sua empresa e aprovadores veem todos os pedidos.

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
no total. As identidades fictícias do seed podem ser selecionadas na página inicial.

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

## Consultas disponíveis

| Endpoint FastAPI | Resposta |
| --- | --- |
| `GET /pedidos` | Lista de pedidos acessíveis, ordenada por número |
| `GET /pedidos/{n_pedido}` | Pedido, cinco documentos, versões e decisões vigentes e progresso obrigatório |
| `GET /documentos/{id}/versoes` | Todas as versões e decisões, da mais recente para a mais antiga |
| `GET /documentos/versoes/{id}/pdf` | PDF da versão solicitada, incluindo versões anteriores |

Os endpoints exigem Bearer JWT. No portal, o servidor Next.js envia a
credencial e entrega o PDF ao visualizador do navegador pela mesma origem.
O Swagger apresenta os esquemas de resposta e permite testar a API.

O detalhamento dos contratos e do fluxo de PDFs está na
[arquitetura](docs/arquitetura.md). Os comandos de teste estão no
[guia de desenvolvimento](docs/desenvolvedores.md).

Upload, reenvio, aprovação e rejeição ficam para a fase de escrita.
Cadastro administrativo, autenticação real, Keycloak e notificações ficam
fora do escopo da Fase 4.

## Como a API identifica usuários e isola os fornecedores?

A página inicial permite escolher um usuário fictício do seed. O FastAPI
consulta a tabela da categoria selecionada e emite um JWT assinado com um
identificador composto, como `fornecedor:1`. O Next.js guarda o JWT em um
cookie HttpOnly e envia o Bearer pelo servidor. Em cada requisição protegida,
o FastAPI valida o token e consulta novamente a identidade e seu vínculo com
a empresa. A role e a empresa vêm do backend.

As consultas de fornecedores restringem os pedidos no SQL pelo vínculo
atual. Consultas por identificador incluem a mesma restrição, inclusive
para documentos, versões e decisões do pedido. Pedidos de outra empresa
recebem o mesmo 404 de um pedido inexistente. Aprovadores podem consultar
todos os pedidos. A API aplica essa regra nas consultas de pedidos, documentos
e versões, inclusive na entrega dos arquivos.

A seleção de demonstração não comprova a identidade real. Sair apaga o cookie
do navegador, e uma cópia do JWT pode continuar válida até expirar. Na
configuração padrão, reiniciar o backend invalida os tokens anteriores.
Uma implantação de produção deve desativar a seleção de demonstração e
integrar autenticação real.
