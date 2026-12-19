# ADR-003 — Armazenamento de PDFs em volume Docker

- **Requisitos relacionados:** RN-03, RN-05, RF-03 a RF-06, RT-01; provocação técnica 2 da seção 7

## Contexto

O protótipo recebe PDFs e deve manter o arquivo de cada versão disponível mesmo quando contêineres são recriados. Os arquivos precisam estar relacionados às versões registradas no PostgreSQL e protegidos contra acesso por fornecedores que não sejam proprietários do pedido.

## Alternativas consideradas

1. Armazenar o conteúdo binário no PostgreSQL (BYTEA).
2. Armazenar arquivos em volume Docker persistente e metadados no PostgreSQL.
3. Utilizar um serviço de armazenamento de objetos, por exemplo Amazon S3.

BYTEA permite uma associação direta e consistência transacional mais simples, mas aumenta o volume de dados binários no banco. Object storage permite evolução para ambientes distribuídos e gerenciamento independente de arquivos, porém acrescentaria infraestrutura ao protótipo.

## Decisão

Utilizar um volume Docker nomeado separado do volume PostgreSQL.

- postgres_data: dados do PostgreSQL.
- documentos_data: arquivos PDF, montado em /app/uploads no contêiner do backend.
- UPLOAD_DIR: variável de ambiente para a raiz de armazenamento.

Configuração de referência (trecho ilustrativo de Compose):

```yaml
services:
  backend:
    environment:
      UPLOAD_DIR: /app/uploads
    volumes:
      - documentos_data:/app/uploads

volumes:
  postgres_data:
  documentos_data:
```

Cada registro de versoes_documento guarda nome_arquivo, caminho_arquivo (relativo e único) e tamanho_bytes, além dos demais metadados da versão.

Exemplo:

| Dado | Valor |
| --- | --- |
| Número do pedido | 4500012589 |
| Tipo | INVOICE |
| Número da versão | 2 |
| Nome original | invoice_corrigida.pdf |
| Caminho relativo | 4500012589/invoice/v2.pdf |
| Caminho físico no contêiner | /app/uploads/4500012589/invoice/v2.pdf |

A estrutura exata de subdiretórios é ilustrativa; o backend deverá gerar caminhos únicos a partir de identificadores controlados, sem depender de caminhos indicados pelo usuário.

## Fluxo de armazenamento e consulta

No envio:

1. Identificar o usuário e verificar pertencimento do pedido e transição permitida.
2. Validar o arquivo e determinar a próxima versão, com controle de concorrência.
3. Gerar um caminho relativo seguro e exclusivo. Gravar o novo PDF sem sobrescrever outro arquivo.
4. Registrar metadados no PostgreSQL e atualizar a situação geral do pedido.
5. Confirmar a operação somente após a gravação e a transação bem-sucedidas.

Na consulta, uma rota autorizada da API (por exemplo, GET /documentos/versoes/{id}/pdf) consulta o registro, verifica as permissões, resolve o caminho relativo sob UPLOAD_DIR e entrega o PDF. A pasta de uploads não será publicada como diretório estático aberto.

O nome original serve para apresentação, não para compor livremente caminhos no sistema de arquivos. O backend precisa impedir que a resolução do caminho escape da raiz de armazenamento.

## Consistência e falhas

O sistema de arquivos e o PostgreSQL não participam da mesma transação.

| Situação | Tratamento |
| --- | --- |
| Gravação do PDF falha | Não confirmar o registro da versão; desfazer a transação SQL e limpar arquivo parcial quando necessário |
| PDF gravado, rollback SQL confirmado | Remover de modo compensatório apenas o arquivo dessa tentativa |
| Resultado do commit SQL incerto | Não remover precipitadamente o arquivo; confirmar/reconciliar a existência do registro |
| Registro aponta para arquivo ausente | Retornar erro apropriado e registrar a inconsistência |
| Interrupção entre gravação e commit | Pode gerar arquivo órfão; prever reconciliação como melhoria futura |

Uploads concorrentes devem ser serializados por pedido/documento, e a escrita deve impedir sobrescrita. Não modificar ou excluir versões anteriores.

O volume preserva dados após a recriação do contêiner, desde que não seja removido. docker compose down -v elimina os volumes e seus dados. A estratégia de backup deve abranger tanto os metadados quanto os arquivos, com consistência entre ambos.

### Comportamento do seed

O seed grava os PDFs antes da tentativa de commit que confirma os metadados e
o marcador da carga. A publicação de cada PDF usa um link para o arquivo
temporário já gravado, em um caminho de destino exclusivo.

| Situação | Comportamento implementado |
| --- | --- |
| Exceção capturada antes da tentativa de commit | O seed tenta remover apenas os PDFs criados pela própria tentativa, enquanto a sessão ainda está aberta. Registra eventuais falhas nessa limpeza e propaga a exceção. O fechamento da sessão reverte a transação pendente. |
| Interrupção abrupta antes do commit | A limpeza pode não ser executada. O fechamento da conexão reverte a transação pendente, e PDFs já gravados podem permanecer órfãos. |
| Falha no commit, inclusive com resultado incerto | O seed propaga o erro e preserva os PDFs. Na próxima execução, se o marcador estiver confirmado, o seed encerra. Se estiver ausente, o seed tenta a carga novamente. |
| PDF existente com conteúdo idêntico | Durante uma tentativa de carga, o seed reaproveita o arquivo após comparar o conteúdo byte a byte. O arquivo existente fica fora da limpeza compensatória. |
| PDF existente com conteúdo divergente | O seed interrompe a carga, preserva o arquivo divergente e aplica o tratamento de exceção anterior ao commit. |

O controle transacional do marcador está descrito no
[ADR-005](005-controle-carga-inicial.md).

## Consequências

- Os PDFs permanecem fora do banco e sua localização pode mudar mediante configuração, sem alterar os caminhos relativos salvos.
- O PostgreSQL mantém metadados, histórico e relações; o backend gerencia a associação lógica com o arquivo.
- Não existe FK entre banco e sistema de arquivos, o que requer compensações para falhas e verificação de inconsistências.
- O armazenamento local é suficiente para o protótipo executado em uma máquina com Docker; não oferece armazenamento compartilhado entre hosts por si só.
- A migração posterior para object storage (como Amazon S3) pode conservar a ideia de uma chave de armazenamento por versão, com autorização pelo backend e políticas apropriadas de acesso.

## Questões a definir na implementação

O limite de tamanho de upload e a técnica concreta de validação do conteúdo PDF serão escolhidos e documentados no desenvolvimento do fluxo de upload. A proposta de produção não exige incorporar S3 agora.

### Implementação do upload na Fase 5

O backend recebe até 10 MiB por arquivo por padrão, valida a estrutura com
pypdf e grava o conteúdo em `{pedido}/{tipo}/v{numero}-{uuid}.pdf`.
O caminho relativo é gerado no servidor. O modo de criação exclusiva
impede sobrescrita e a gravação é sincronizada antes do commit SQL.
O nome original tratado fica nos metadados.

O fluxo remove somente o arquivo criado pela tentativa quando a escrita
falha ou quando há erro antes do commit. Uma exceção durante a chamada
de commit preserva o PDF, pois o resultado pode ser incerto. A mesma
ressalva sobre órfãos após uma interrupção abrupta se aplica. Os caminhos
e a rotina de publicação do seed continuam descritos na seção anterior.

O [ADR-008](008-bloqueio-escritas-por-pedido.md) define o protocolo de
serialização das escritas. Veja os [contratos de upload](../arquitetura.md#envio-de-pdfs).

## Referências

- [Requisitos e regras de negócio](../requisitos.md)
- [Modelo de dados](../banco-de-dados.md)
- [ADR-002 — Versionamento de documentos](002-versionamento-documentos.md)
