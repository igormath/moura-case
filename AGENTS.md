# AGENTS.md

## Contexto do projeto

Protótipo de gestão de documentos comerciais e logísticos
associados a pedidos de compra, desenvolvido para o teste
técnico da Moura.

Priorizar simplicidade, qualidade do código, aderência aos
requisitos e facilidade de manutenção. Evitar overengineering.

## Fontes de contexto

- Regras de negócio: docs/requisitos.md
- Arquitetura: docs/arquitetura.md
- Modelagem: docs/banco-de-dados.md
- Desenvolvimento: docs/desenvolvedores.md
- Decisões arquiteturais: docs/decisoes/

Consultar os documentos pertinentes à tarefa antes de
iniciar a implementação.

Caso identifique divergências entre a implementação e a
documentação, comunicar a inconsistência antes de alterar
decisões arquiteturais ou regras de negócio estabelecidas.

## Stack tecnológica

- Frontend: Next.js, React e TypeScript.
- Backend: Python e FastAPI.
- Banco de dados: PostgreSQL.
- ORM: SQLAlchemy.
- Migrations: Alembic.
- Driver PostgreSQL: Psycopg 3.
- Infraestrutura: Docker e Docker Compose.

Não introduzir tecnologias ou dependências desnecessárias
sem justificativa.

## Diretrizes de desenvolvimento

- Respeitar as decisões arquiteturais existentes.
- Manter separação de responsabilidades entre os módulos.
- Utilizar nomes claros e consistentes.
- Evitar duplicação desnecessária de código.
- Priorizar soluções simples e legíveis.
- Não implementar funcionalidades fora do escopo da tarefa.
- Não antecipar funcionalidades opcionais que ainda não
  tenham sido solicitadas.

## Banco de dados

- Respeitar a modelagem definida em docs/banco-de-dados.md.
- Utilizar Alembic para alterações estruturais.
- Versionar todas as migrations.
- Não modificar migrations já aplicadas.
- Garantir integridade referencial e transacional.
- Preservar o histórico de documentos, versões e decisões.
- Garantir que os seeds sejam idempotentes.
- Utilizar exclusivamente dados fictícios.

## Segurança e controle de acesso

- Verificar permissões no backend.
- Não confiar exclusivamente nas validações do frontend.
- Garantir o isolamento de dados entre fornecedores.
- Não expor diretamente o diretório de armazenamento
  dos PDFs.
- Não versionar segredos, credenciais reais ou arquivos .env.

## Infraestrutura

- A aplicação completa deve iniciar com:

  docker compose up --build

- Não exigir etapas manuais adicionais para inicialização.
- Preservar a persistência dos dados e arquivos por meio
  dos volumes configurados.
- Não executar operações destrutivas sobre bancos ou volumes
  existentes sem autorização.

## Documentação

- Atualizar a documentação pertinente quando uma
  implementação modificar o comportamento documentado.
- Registrar novas decisões arquiteturais em docs/decisoes/.
- Não alterar retroativamente o significado de ADRs aceitos.
- Caso uma decisão seja substituída, registrar a nova decisão
  e indicar qual ADR foi substituído.
- Não documentar funcionalidades inexistentes como
  implementadas.
- Manter o AGENTS.md conciso, evitando duplicar informações
  disponíveis nos demais documentos.

## Testes e validação

- Executar os testes pertinentes às funcionalidades alteradas.
- Priorizar testes de regras de negócio, controle de acesso,
  integridade e preservação do histórico.
- Não afirmar que uma funcionalidade foi validada sem
  executar a respectiva verificação.
- Comunicar limitações encontradas durante a validação.

## Git

- Utilizar commits pequenos, coesos e descritivos.
- Seguir o padrão Conventional Commits.
- Não incluir arquivos temporários, dependências instaladas
  ou segredos nos commits.
- Não realizar push sem autorização.

## Critérios de conclusão

Uma tarefa será considerada concluída quando:

- A implementação atender aos requisitos relacionados.
- As validações pertinentes tiverem sido executadas.
- A documentação afetada estiver atualizada.
- As migrations necessárias estiverem versionadas.
- As limitações e pendências estiverem explicitadas.

Ao finalizar uma tarefa, informar:
- Resumo das alterações.
- Testes e validações executados.
- Documentação atualizada.
- Limitações ou pendências.
- Commits realizados, quando aplicável.
