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
        front -->|Consultas, Range, uploads e decisões com Bearer JWT| api
        api -->|JSON ou streaming de PDF| front
        api -->|Identidade, escopo e caminho registrado| db
        api -->|Leitura e gravação exclusiva em UPLOAD_DIR| docs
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
| `backend/app/upload_pdf.py` | Leitura limitada do multipart e validação estrutural |
| `backend/app/uploads.py` | Autorização de escrita, gravação exclusiva, versionamento e transação |
| `backend/app/decisoes.py` | Validação e registro imutável da decisão sobre uma versão |
| `backend/app/escritas.py` | Bloqueio compartilhado por pedido e chamada ao cálculo do estado geral |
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
pedido, documento e versão. O detalhe lê o estado persistido do pedido
e a maior versão de cada documento no mesmo comando SQL, preservando
uma visão consistente quando uma escrita é confirmada durante a leitura.
Junções carregam autores, aprovadores,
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
| `/documentos/{id}/versoes` | Rota POST explícita para encaminhar um multipart de upload ao FastAPI |
| `/documentos/versoes/{id}/decisao` | Rota POST explícita para encaminhar a decisão ao FastAPI |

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

## Envio de PDFs

`POST /documentos/{id}/versoes` recebe exatamente um arquivo no campo
`arquivo` de `multipart/form-data`. O ID é o do documento lógico. Um
sucesso retorna 201 com `versao` no formato `VersaoResumo` da leitura,
`estado_documento` com `EM_ANALISE` e `estado_pedido` com a situação
recalculada. O contrato Swagger declara o arquivo e a autenticação Bearer.

| Status | Condição |
| --- | --- |
| 401 | Identidade ausente, inválida ou expirada |
| 403 | Role insuficiente ou origem divergente/ausente no BFF |
| 404 | Documento inexistente ou fora do escopo |
| 409 | Documento já em análise ou aprovado |
| 413 | Tamanho real do arquivo ou do corpo acima do limite |
| 415 | Tipo da requisição, extensão ou tipo declarado do arquivo incompatível |
| 422 | Formulário, nome ou conteúdo do PDF inválido |
| 500 | Falha operacional na gravação ou no processamento |
| 503 | Banco indisponível ou falha de comunicação entre BFF e API |

O BFF verifica `SESSION_ORIGIN`, recupera o JWT do cookie HttpOnly e
transmite o multipart à rota FastAPI específica. Ambos contam os bytes
recebidos, com até 64 KiB de margem para a estrutura do multipart.
O backend verifica também o tamanho do arquivo sem contar o envelope.
O limite padrão por arquivo é 10 MiB. Arquivos maiores que o limite de
spooling do parser são transferidos para um temporário. O backend limpa
esses temporários ao fim da operação, inclusive em falhas de parsing.
O Starlette está fixado na versão testada porque a limpeza de uma parte
multipart truncada usa o registro de temporários do próprio parser.
O tipo declarado, a assinatura e a leitura estrutural com pypdf são
checagens complementares. Exige-se uma página acessível sem senha.
Essa validação tem alcance estrutural. Antimalware, sanitização completa
e verificação da legitimidade do PDF exigem controles próprios.

A transação inicial de leitura termina antes do recebimento. Depois da
validação, a transação de escrita bloqueia a linha do pedido com
`FOR UPDATE OF pedidos_compra`, revalida o acesso e consulta novamente as
versões vigentes. A versão 1 é criada para PENDENTE e a próxima para REJEITADO.
O arquivo fica sob `UPLOAD_DIR` em `{pedido}/{tipo}/v{n}-{uuid}.pdf`,
com criação exclusiva. O nome fornecido, sem componentes de caminho ou
caracteres de controle e limitado a 255 caracteres, fica só nos metadados.
O backend insere e consulta a versão nova e usa as funções de domínio
para recalcular o estado do pedido com os obrigatórios. Os dois registros
são confirmados na mesma transação. O BFF encaminha a resposta sem cache
e sem retry automático. O detalhe do pedido refaz suas consultas após
sucesso ou conflito e o histórico é lido na respectiva página.

A transação SQL cobre metadados e estado do pedido. O volume tem consistência
por compensação. O backend remove somente o arquivo criado pela tentativa
quando há falha de gravação ou falha conhecida antes de iniciar o commit.
Uma exceção durante o commit preserva o arquivo e gera log para diagnóstico.
Uma interrupção abrupta também pode deixar arquivo órfão. A reconciliação
fica como possibilidade de evolução.

Veja o [ADR-003](decisoes/003-armazenamento-pdfs.md) e o
[ADR-008](decisoes/008-bloqueio-escritas-por-pedido.md).

## Decisões sobre versões

`POST /documentos/versoes/{id}/decisao` recebe o ID decimal da versão e
um JSON com `resultado` igual a `APROVADO` ou `REJEITADO`. Para aprovar,
`{"resultado":"APROVADO"}` é suficiente. Para rejeitar, inclua
`motivo` com texto. O backend remove os espaços das extremidades. Um
motivo em branco na aprovação vira `null`. O campo usa `TEXT` no banco
e o contrato rejeita campos extras.

Somente a role `APROVADOR` pode registrar a decisão, sobre pedidos de
qualquer fornecedor. O backend determina o autor a partir da sessão e
registra o horário em UTC. A resposta 201 tem este formato.

```json
{
  "decisao": {
    "id": "23",
    "versao_documento_id": "19",
    "aprovador_id": "1",
    "resultado": "REJEITADO",
    "motivo": "Corrigir o valor da Invoice",
    "aprovador": "Carla Exemplo",
    "decidido_em": "2026-12-19T17:00:00Z"
  },
  "estado_documento": "REJEITADO",
  "estado_pedido": "REJEITADO"
}
```

| Status | Condição |
| --- | --- |
| 401 | Identidade ausente, inválida ou expirada |
| 403 | Role insuficiente ou origem ausente ou divergente no BFF |
| 404 | Versão inexistente |
| 409 | Versão histórica, decisão existente ou estado incompatível |
| 422 | JSON, resultado, motivo ou campos inválidos |
| 500 | Falha operacional |
| 503 | PostgreSQL indisponível ou falha de comunicação entre BFF e API |

A primeira consulta obtém a associação ao pedido e ao documento. A transação
de escrita trava a mesma linha do pedido usada no upload, revalida a
identidade e consulta a versão vigente e sua decisão com dados atualizados.
Somente a versão vigente em `EM_ANALISE` pode receber uma decisão.
A restrição única de `decisoes.versao_documento_id` reforça essa regra.
A inserção e o estado geral calculado pelas funções de domínio são
confirmados juntos. Apenas documentos obrigatórios influenciam o estado
geral. A transação reverte ambas as escritas se a atualização do pedido
falhar. A trava dura até o fim da transação, durante a qual são realizadas
somente operações no banco. A abertura do PDF é uma leitura independente.
[ADR-008](decisoes/008-bloqueio-escritas-por-pedido.md)

O BFF exige `Origin` igual à origem configurada em `SESSION_ORIGIN` e
envia o Bearer usando o cookie HttpOnly. O portal mostra a ação somente
para aprovadores nas versões vigentes em análise. Em 201 ou 409, atualiza
a página com os dados do backend. Em caso de resultado incerto, a consulta
ao histórico permite verificar o efeito da operação antes de outra tentativa.
O BFF encaminha cada solicitação uma vez.

O detalhe do pedido e o histórico exibem a decisão, o motivo, o autor e a
data aos dois perfis autorizados a ler o pedido. O fornecedor pode reenviar
uma versão rejeitada. As versões anteriores, seus PDFs e suas decisões
permanecem consultáveis. A decisão é imutável pelo portal e pela API.
