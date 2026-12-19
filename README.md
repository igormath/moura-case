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

## Envio, análise e reenvio

No detalhe do pedido, use **Enviar PDF** em um documento pendente ou
**Reenviar PDF** em um rejeitado. Com Bruno Exemplo, o pedido **4500012594**
tem documentos pendentes e o **4500012590** tem uma Invoice rejeitada.
A versão enviada fica **Em análise**. O histórico continua mostrando os
PDFs anteriores e as respectivas decisões, com o motivo da rejeição.
Para completar o ciclo no pedido **4500012594**, envie a Invoice e a Packing
List como Bruno Exemplo. Troque para Carla Exemplo e abra o PDF da Invoice.
No pedido ou no histórico, selecione **Rejeitar**, informe o motivo e confirme.
Volte para Bruno, consulte o motivo e reenvie a Invoice. Como Carla, aprove
a nova versão e a Packing List. O pedido passa a **Aprovado** e o histórico
exibe os dois PDFs da Invoice com as respectivas decisões.

A rejeição exige motivo e a aprovação aceita um motivo opcional. Cada versão
vigente em análise recebe uma única decisão, com aprovador e horário
registrados pelo backend. A decisão e o estado geral são confirmados na
mesma transação.

O limite padrão é **10 MiB** por arquivo, configurável por
`MAX_UPLOAD_SIZE_BYTES`. O backend verifica extensão, tipo declarado,
assinatura e estrutura com pypdf, incluindo a leitura de ao menos uma página
sem senha. A verificação é estrutural. Análise antimalware, sanitização e
verificação da legitimidade ficam fora desse escopo.

A suíte prioriza autorização, transições, disputas simultâneas e falhas na
gravação ou no commit. O fluxo no navegador exercita os dois perfis do
primeiro envio à aprovação. Esses cenários verificam o isolamento das empresas, a
preservação do histórico e a coerência entre o banco e os PDFs. Veja os
[comandos de teste](docs/desenvolvedores.md#testes-de-sessão-consultas-envios-e-decisões).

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

## Notificações e escopo do protótipo

O fornecedor consulta a rejeição no portal. Uma evolução seria enviar e-mail
via SMTP após a confirmação da transação, com uma fila persistida para
repetir falhas de entrega e Mailpit para demonstração local. Notificações,
edição ou reversão de decisões e autenticação real ficam fora desta fase.



## Provocações técnicas

### 1. Como você modelou os documentos, as versões e as decisões para não perder o histórico?

### 2. Onde e como você guardou os PDFs? O que mudaria para um ambiente de produção?

### 3. Como o back-end sabe quem é o usuário e impede que um fornecedor veja os pedidos de outro?

### 4. Como garantir que o arquivo enviado é mesmo um PDF, e qual tamanho máximo você aceitaria?

### 5. Que testes você escreveria primeiro e por quê?

### 6. Como você avisaria o fornecedor de uma rejeição (e-mail, Teams, outro)? Que ferramenta usaria?
