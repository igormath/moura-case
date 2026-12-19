# Requisitos e regras de negócio

## 1. Contexto e escopo

O protótipo permite que fornecedores enviem documentos comerciais e logísticos associados a pedidos de compra e acompanhem a análise pela equipe de Compras da Moura.

Fonte primária: especificação do teste técnico, arquivo case_tecnico.pdf, seções 1–10. Este documento organiza os requisitos do case e acrescenta, de forma identificada, as decisões de implementação já tomadas. Os identificadores RN, RF e RT são adotados para facilitar a rastreabilidade e não fazem parte do PDF original.

Utilizar exclusivamente dados fictícios. Integração com ERP, CI/CD, hospedagem e tela de cadastro de pedidos não são exigidos. Priorizar o fluxo completo e demonstrável antes dos diferenciais.

### Pedido de referência

| Número | Fornecedor | País | Modal | Data |
| --- | --- | --- | --- | --- |
| 4500012589 | Fornecedor Exemplo Ltd. | Argentina | Marítimo | 10/11/2026 |

O sistema precisa suportar outros pedidos, fornecedores, países e modais fictícios.

## 2. Regras de negócio

### RN-01 — Obrigatoriedade documental (seção 4.1)

| Tipo | Obrigatório quando |
| --- | --- |
| Invoice | Sempre |
| Packing List | Sempre |
| BL (Bill of Lading) | Modal marítimo |
| AWB (Air Waybill) | Modal aéreo |
| CO (Certificado de Origem) | País de origem na América do Sul |

Modais válidos: marítimo, aéreo e rodoviário.

Países da América do Sul considerados no case: Argentina, Bolívia, Brasil, Chile, Colômbia, Equador, Guiana, Paraguai, Peru, Suriname, Uruguai e Venezuela.

Documentos opcionais podem ser enviados e analisados normalmente, porém não influenciam a situação geral do pedido. A interface identifica explicitamente quais documentos são obrigatórios.

| Modal | Origem na América do Sul? | Documentos obrigatórios |
| --- | --- | --- |
| Marítimo | Sim | Invoice, Packing List, BL, CO |
| Marítimo | Não | Invoice, Packing List, BL |
| Aéreo | Sim | Invoice, Packing List, AWB, CO |
| Aéreo | Não | Invoice, Packing List, AWB |
| Rodoviário | Sim | Invoice, Packing List, CO |
| Rodoviário | Não | Invoice, Packing List |

**Decisão de implementação:** a obrigatoriedade é calculada no backend a partir do modal e do indicador america_do_sul do país. Não é armazenada em uma coluna de documentos.

### RN-02 — Estados individuais (seção 4.2)

| Estado | Significado |
| --- | --- |
| PENDENTE | Nenhuma versão foi enviada |
| EM_ANALISE | A versão atual foi enviada e aguarda decisão |
| APROVADO | A versão atual foi aprovada pela Moura |
| REJEITADO | A versão atual foi rejeitada, com motivo visível ao fornecedor |

```mermaid
stateDiagram-v2
    state "Pendente" as PENDENTE
    state "Em análise" as EM_ANALISE
    state "Aprovado" as APROVADO
    state "Rejeitado" as REJEITADO
    [*] --> PENDENTE
    PENDENTE --> EM_ANALISE: enviar PDF
    EM_ANALISE --> APROVADO: aprovar
    EM_ANALISE --> REJEITADO: rejeitar com motivo
    REJEITADO --> EM_ANALISE: reenviar PDF
```

Só o envio inicial ou o reenvio de um documento rejeitado cria uma versão no fluxo definido. Não é permitido substituir um arquivo em análise, reenviar um aprovado ou decidir novamente sobre versão que já recebeu decisão.

### RN-03 — Histórico e decisões (seções 4.2 e 5)

- O reenvio cria uma nova versão.
- O arquivo anterior e a decisão anterior não podem ser apagados nem sobrescritos.
- O aprovador decide sobre uma versão específica, e não sobre o pedido inteiro.
- Para rejeitar, é obrigatório fornecer motivo não vazio.
- O fornecedor deve visualizar o motivo e ao menos a versão anterior com a decisão tomada.
- O histórico pertence ao pedido e está sujeito às mesmas permissões de acesso.

**Decisões de implementação:** manter todas as versões e decisões; permitir no máximo uma decisão por versão; motivo de aprovação opcional (interpretação da seção 4.2, que exige motivo de rejeição, diante da redação da seção 5). Ver [ADR-002](decisoes/002-versionamento-documentos.md).

### RN-04 — Situação geral do pedido (seção 4.3)

O pedido só pode ser aprovado quando todos os documentos obrigatórios estiverem aprovados. O case permite escolher como representar situações com estados diferentes.

**Regra adotada no projeto**, em ordem de prioridade:

1. REJEITADO: ao menos um documento obrigatório está rejeitado.
2. PENDENTE: não há obrigatório rejeitado e ao menos um obrigatório está pendente.
3. EM_ANALISE: não há obrigatório rejeitado ou pendente e há obrigatório em análise.
4. APROVADO: todos os documentos obrigatórios estão aprovados.

Rejeições e pendências têm prioridade porque exigem ação do fornecedor. O estado de documentos opcionais é ignorado neste cálculo. A regra deve ser explicada no README.

**Decisão de implementação:** persistir o estado geral em pedidos_compra.estado e recalculá-lo na mesma transação SQL de cada envio, reenvio ou decisão. O estado individual do documento é derivado da versão atual e da sua decisão.

Exemplo: pedido marítimo da Argentina com Invoice, Packing List, BL e CO aprovados continua aprovado mesmo que AWB (opcional) esteja rejeitado.

### RN-05 — Perfis e autorização (seção 4.4)

| Operação | Usuário fornecedor | Aprovador Moura |
| --- | --- | --- |
| Listar e visualizar pedidos | Apenas da própria empresa | Todos |
| Visualizar PDFs e histórico | Apenas dos próprios pedidos | Todos |
| Enviar PDF | Apenas documentos pendentes dos próprios pedidos | Não |
| Reenviar PDF | Apenas dos próprios pedidos com documento rejeitado | Não |
| Aprovar ou rejeitar versão em análise | Não | Sim |
| Consultar motivo de rejeição | Apenas dos próprios pedidos | Todos |

A identidade e o vínculo com o fornecedor devem ser verificados no backend. Isto se aplica inclusive a acessos diretos a identificadores de pedidos, documentos, versões, arquivos e histórico. Ocultar ações no frontend, por si só, não concede nem restringe permissões.

A especificação permite seleção de perfil/identidade de demonstração sem login real. Essa seleção simula a identificação para fins do protótipo; não constitui autenticação de produção. A Fase 3 implementa a seleção de identidades existentes, o JWT de demonstração e o cookie de sessão no Next.js. A Fase 4 aplica essa política aos endpoints de pedidos, histórico e PDFs, incluindo versões anteriores. Veja os [ADRs de sessão](decisoes/006-identificacao-e-gerenciamento-de-sessao.md) e de [autorização](decisoes/007-autorizacao-e-isolamento-fornecedores.md). A empresa associada à identidade deve ser consultada no backend, sem confiar em um fornecedor_id arbitrariamente enviado pelo cliente.

## 3. Requisitos funcionais (seção 5)

| ID | Requisito | Critério de aceitação |
| --- | --- | --- |
| RF-01 | Listar pedidos | Mostrar número, fornecedor, país, modal e situação geral; respeitar RN-05 |
| RF-02 | Detalhar pedido | Mostrar os cinco tipos, obrigatoriedade, estado atual e ações disponíveis ao perfil |
| RF-03 | Enviar PDF | Um usuário fornecedor autorizado envia arquivo para documento pendente e o estado muda para EM_ANALISE |
| RF-04 | Analisar documento | Aprovador visualiza PDF e aprova ou rejeita a versão em análise; rejeição exige motivo |
| RF-05 | Reenviar | Usuário fornecedor vê motivo de rejeição, envia novo PDF e cria versão seguinte em análise |
| RF-06 | Consultar histórico | Exibir ao menos a versão anterior de cada documento e a respectiva decisão; preservar arquivos e decisões anteriores |

A Fase 4 implementa RF-01, a consulta de RF-02 e RF-06. A Fase 5 acrescenta
as ações de envio de RF-02, o envio de RF-03 e o reenvio de RF-05.
Somente fornecedores autorizados enviam PDFs, com limite padrão de 10 MiB e
validação estrutural. O envio muda o estado documental para EM_ANALISE e
recalcula o estado geral conforme RN-04, preservando todo o histórico.
A Fase 6 implementa RF-04 e as ações de análise de RF-02. O aprovador pode
decidir sobre a versão vigente em análise de qualquer documento, inclusive
opcionais. Cada versão admite uma única decisão imutável, com autor e horário
atribuídos pelo backend. A rejeição exige motivo com conteúdo. O fornecedor
consulta a rejeição e pode reenviar, preservando o histórico. A decisão e
o estado do pedido são confirmados na mesma transação e usam a trava por
pedido compartilhada com os envios.
[Contrato e concorrência](arquitetura.md#decisões-sobre-versões)

Edição, exclusão ou reversão de decisões, notificações e autenticação real
ficam fora da Fase 6.

## 4. Requisitos técnicos (seções 3 e 6)

| ID | Requisito |
| --- | --- |
| RT-01 | Subir toda a aplicação em máquina com Docker e Compose mediante docker compose up --build |
| RT-02 | Manter docker-compose.yml na raiz com todos os serviços |
| RT-03 | Inicializar banco e dados automaticamente, sem passos manuais |
| RT-04 | Utilizar seed fictício que demonstre as regras da seção 4 e o isolamento entre fornecedores |
| RT-05 | Disponibilizar .env.example com variáveis necessárias, sem segredos reais no repositório |
| RT-06 | Manter commits pequenos e descritivos |

Stack escolhida entre as opções do case: Next.js (React e TypeScript), FastAPI (Python), PostgreSQL, Docker e Docker Compose. SQLAlchemy, Alembic e Psycopg 3 são escolhas de implementação.

## 5. Cenários de demonstração e validação

Os seguintes cenários orientam o seed e a validação do fluxo. Consulte o
[guia de desenvolvimento](desenvolvedores.md#testes-de-sessão-consultas-envios-e-decisões)
para executar as suítes e as verificações de persistência.

| Cenário | Resultado esperado |
| --- | --- |
| Seis combinações de modal e origem sul-americana ou não | Obrigatoriedade correta para cada tipo |
| Usuário de fornecedor A tenta visualizar pedido, versão ou PDF do fornecedor B | Acesso negado sem exposição do conteúdo |
| Usuários da mesma empresa consultam seus pedidos | Ambos podem acessar os pedidos da empresa |
| Aprovador consulta pedidos de fornecedores diferentes | Acesso permitido |
| Fornecedor tenta aprovar ou rejeitar | Acesso negado |
| Aprovador tenta enviar PDF como fornecedor | Acesso negado |
| Envio inicial | Versão 1 em análise |
| Rejeição sem motivo ou motivo em branco | Operação recusada |
| Rejeição seguida de reenvio | Nova versão em análise; rejeição e PDF anteriores preservados |
| Decisão repetida, envio sobre documento em análise ou aprovado | Operação recusada |
| Estados obrigatórios mistos | Aplicação da prioridade definida em RN-04 |
| Documento opcional rejeitado e obrigatórios aprovados | Pedido permanece aprovado |
| Reinicialização do Compose | Seed não duplica registros nem sobrescreve dados existentes; PDFs persistem |

O seed deve conter o pedido de referência, ao menos dois fornecedores com usuários distintos, aprovadores e pedidos representativos das seis combinações de RN-01. Se forem incluídas versões no seed, gerar PDFs fictícios válidos e respectivas decisões coerentes.

## 6. Questões obrigatórias para o README (seção 7)

A entrega deve responder de forma sucinta:

1. Como a modelagem preserva histórico de documentos, versões e decisões.
2. Onde os PDFs são armazenados e o que mudaria em produção.
3. Como o backend identifica o usuário e impede acesso a pedidos de outra empresa.
4. Como verificar que o upload é realmente PDF e qual limite de tamanho seria adotado.
5. Quais testes seriam priorizados e por quê.
6. Como notificar fornecedor de rejeição e qual ferramenta seria utilizada.

As respostas devem refletir o que for efetivamente implementado ou distinguir explicitamente propostas e melhorias futuras.

## 7. Diferenciais opcionais (seção 8)

Implementar somente após o fluxo obrigatório funcionar:

- Testes automatizados de regras de negócio.
- Validação do conteúdo PDF no backend, além da extensão.
- Documentação Swagger/OpenAPI.
- Notificação de rejeição por e-mail (inclusive simulada).
- Notificação Microsoft Teams (inclusive simulada).
- Chat por pedido com autor e data/hora.
- Histórico completo em linha do tempo, implementado na Fase 7. O histórico documental reúne envios, reenvios e decisões do mais recente ao mais antigo. Em caso de empate, aparecem primeiro a versão mais alta e, na mesma versão, a decisão. Inclui responsáveis, motivos registrados, indicação da versão vigente e acesso protegido aos PDFs históricos.
- Autenticação real.

A Fase 5 fixa o padrão de 10 MiB e usa pypdf para a validação estrutural.
Autenticação real e notificações continuam como possibilidades de evolução.

## 8. Entrega e avaliação (seções 9 e 10)

A conversa técnica prevista tem aproximadamente 30 minutos: 10 para demonstração, 10 para arquitetura/decisões e 10 para perguntas. O case avalia aderência, fluxo principal, organização do código, modelagem, usabilidade, validações, autorização e capacidade de explicar decisões e limitações.

Documentar no README qualquer requisito não concluído e como seria implementado. O prazo e o canal de envio são informados pela equipe responsável pelo teste.

Ver também [Modelagem do banco de dados](banco-de-dados.md) e os ADRs em [decisoes/](decisoes/).
