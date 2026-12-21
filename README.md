# Case Técnico Moura

Protótipo de gestão de documentos comerciais e logísticos associados a
pedidos de compra, desenvolvido para o teste técnico da Moura.

O portal disponibiliza consulta de pedidos, progresso dos documentos
obrigatórios, histórico de versões e decisões e visualização protegida de PDFs.
Selecione uma identidade fictícia e abra **Consultar pedidos**. Fornecedores
podem enviar ou reenviar PDFs nos pedidos da própria empresa. Aprovadores
podem consultar todos os pedidos e decidir sobre as versões em análise.

## Stack

- Frontend e BFF com Next.js, React e TypeScript.
- API em Python com FastAPI.
- PostgreSQL com SQLAlchemy, Psycopg 3 e migrations Alembic.
- Execução local com Docker e Docker Compose.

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

## API de pedidos e documentos

| Endpoint FastAPI | Resposta |
| --- | --- |
| `GET /pedidos` | Lista de pedidos acessíveis, ordenada por número |
| `GET /pedidos/{n_pedido}` | Pedido, cinco documentos, versões e decisões vigentes e progresso obrigatório |
| `GET /documentos/{id}/versoes` | Todas as versões e decisões, da mais recente para a mais antiga |
| `POST /documentos/{id}/versoes` | Envio ou reenvio no campo multipart `arquivo`. Responde 201 com a versão e os estados atualizados |
| `POST /documentos/versoes/{id}/decisao` | Aprovação ou rejeição da versão vigente por um aprovador. Responde 201 com a decisão e os estados atualizados |
| `GET /documentos/versoes/{id}/pdf` | PDF da versão solicitada, incluindo versões anteriores |

Os endpoints exigem Bearer JWT. No portal, o servidor Next.js envia a
credencial e entrega o PDF ao visualizador do navegador pela mesma origem.
O Swagger apresenta os esquemas de resposta e permite testar a API.

O detalhamento dos contratos e do fluxo de PDFs está na
[arquitetura](docs/arquitetura.md). Os comandos de teste estão no
[guia de desenvolvimento](docs/desenvolvedores.md).

## Resposta às provocações técnicas

### 1. Como você modelou os documentos, as versões e as decisões para não perder o histórico?

Criei uma tabela chamada documentos, esta tabela está relacionada com pedido_compra. Também criei uma tabela chamada de versoes_documentos, que armazena, entre outras informações, se essa é a primeira versão do documento enviada, a segunda, a terceira (em caso de rejeições anteriores), etc, além do usuário responsável pelo envio e a data e hora em que o documento foi enviado.

A cada versão do documento pode estar associada a uma decisão, cujo resultado pode ser aprovado ou rejeitado, e um motivo (opcional caso tenha sido aprovado e obrigatório caso tenha sido rejeitado). Cada decisão guarda o usuário aprovador e um timestamp para ordenação do mais recente ao mais antigo. Este timestamp ajuda a determinar o estado do documento, a partir da sua versão mais recente e da respectiva decisão, quando existente.

Após o primeiro envio, uma nova versão do documento só pode ser enviada caso o documento seja rejeitado. As versões existentes, os PDFs e as decisões anteriores não podem ser excluídas (não há sequer rota no back-end para isso), apenas atualizadas por uma versão posterior.

### 2. Onde e como você guardou os PDFs? O que mudaria para um ambiente de produção?

Os PDFs foram guardados em um volume no Docker, montado em um diretório do contêiner do back-end. No Postgresql são armazenados os metadados dos arquivos, incluindo seus caminhos relativos, nomes originais e tamanhos.

Em um ambiente de produção, a depender da quantidade de fornecedores e integrantes da equipe de compras que avaliam os pedidos de compra, poderia ser interessante utilizar um serviço de armazenanamento como o do Amazon S3. Isso facilitaria a escalabilidade horizontal da aplicação, permitindo que diferentes instâncias do back-end acessem os mesmos arquivos.

### 3. Como o back-end sabe quem é o usuário e impede que um fornecedor veja os pedidos de outro?

Quando o usuário é selecionado no front-end, o back-end gera um token JWT assinado, com informações como o id do usuário e sua role (fornecedor ou aprovador). A cada requisição a uma rota protegida, o back-end valida o token e consulta o banco de dados para verificar a identidade do usuário e seu vínculo atual com o fornecedor.

Além disso, caso o usuário seja fornecedor, as consultas SQL são restringidas aos pedidos do seu fornecedor. Assim, mesmo que o usuário manipule os ids na URL ou faça chamadas diretamente à API, somente terá acesso aos recursos autorizados.

### 4. Como garantir que o arquivo enviado é mesmo um PDF, e qual tamanho máximo você aceitaria?

A validação do arquivo é realizada pelo back-endm verificando a extensão, o MIME type declarado e a assinatura do arquivo. Além disso estou utilizando também a biblioteca pypdf para realizar yuma validação estrutural do PDF.

O tamanho máximo aceitável é de 10mb, configurável via variável de ambiente (MAX_UPLOAD_SIZE_BYTES), julgo ser um tamanho mais do que suficiente para um arquivo PDF.

### 5. Que testes você escreveria primeiro e por quê?

Comecei pelos testes de autorização. Limitações impostas pela autorização não são uma característica pontual da aplicação, mas sim estão presentes em quase todas as rotas da aplicação. A consequência disso é que, na medida em que as etapas do desenvolvimento vão avançando, os testes de regressão garantem que as regras de autorização, mesmo as mais iniciais implementadas no código ainda estejam funcionando.

### 6. Como você avisaria o fornecedor de uma rejeição (e-mail, Teams, outro)? Que ferramenta usaria?

Essa funcionalidade não foi implementada, mas priorizaria o e-mail, por ser um canal de comunicação consolidado entre empresas e permitir o registro das comunicações entre a Moura e seus fornecedores. 

Para isso, utilizaria o Resend, por já possuir experiência com sua API em outras aplicações. O envio da notificação ocorreria após a confirmação da transação que registra a rejeição no banco de dados.
