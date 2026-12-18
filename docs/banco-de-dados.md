# Modelagem do banco de dados

## 1. Objetivo

O PostgreSQL armazena empresas fornecedoras, seus usuários, aprovadores da Moura, pedidos de compra, documentos e o histórico de envios e decisões. O conteúdo dos PDFs permanece em um volume Docker; o banco mantém os respectivos metadados e caminhos relativos.

Este documento descreve o modelo lógico aprovado para implementação com SQLAlchemy, Psycopg 3 e migrations do Alembic. Não representa uma estrutura já implantada ou validada.

## 2. Diagrama entidade-relacionamento

```mermaid
erDiagram
    FORNECEDORES ||--o{ USUARIOS_FORNECEDOR : possui
    FORNECEDORES ||--o{ PEDIDOS_COMPRA : possui
    PAISES_ORIGEM ||--o{ PEDIDOS_COMPRA : origina
    PEDIDOS_COMPRA ||--o{ DOCUMENTOS : contem
    TIPOS_DOCUMENTO ||--o{ DOCUMENTOS : classifica
    DOCUMENTOS ||--o{ VERSOES_DOCUMENTO : possui
    USUARIOS_FORNECEDOR ||--o{ VERSOES_DOCUMENTO : envia
    VERSOES_DOCUMENTO ||--o| DECISOES : recebe
    APROVADORES ||--o{ DECISOES : registra

    FORNECEDORES {
        bigint id PK
        varchar nome
    }
    USUARIOS_FORNECEDOR {
        bigint id PK
        bigint fornecedor_id FK
        varchar nome
        varchar email UK
    }
    APROVADORES {
        bigint id PK
        varchar nome
        varchar email UK
    }
    PAISES_ORIGEM {
        bigint id PK
        varchar nome UK
        boolean america_do_sul
    }
    PEDIDOS_COMPRA {
        varchar n_pedido PK
        bigint fornecedor_id FK
        bigint pais_origem_id FK
        enum modal
        enum estado
        date data
    }
    TIPOS_DOCUMENTO {
        bigint id PK
        varchar codigo UK
        varchar nome
    }
    DOCUMENTOS {
        bigint id PK
        varchar n_pedido FK
        bigint tipo_documento_id FK
    }
    VERSOES_DOCUMENTO {
        bigint id PK
        bigint documento_id FK
        integer numero_versao
        varchar nome_arquivo
        varchar caminho_arquivo UK
        bigint tamanho_bytes
        bigint enviado_por FK
        timestamptz enviado_em
    }
    DECISOES {
        bigint id PK
        bigint versao_documento_id FK,UK
        bigint aprovador_id FK
        enum resultado
        text motivo
        timestamptz decidido_em
    }
```

## 3. Dicionário de dados

Todas as chaves primárias são obrigatórias. Os IDs numéricos são gerados pelo PostgreSQL (preferencialmente por colunas identity). PK = chave primária; FK = chave estrangeira; UK = restrição de unicidade.

### 3.1. fornecedores

Representa a empresa fornecedora, independentemente de seus usuários.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| nome | VARCHAR(150) | NOT NULL |

### 3.2. usuarios_fornecedor

Representa os usuários de uma empresa fornecedora. Uma empresa pode ter vários usuários; cada usuário pertence a exatamente uma empresa.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| fornecedor_id | BIGINT | NOT NULL, FK → fornecedores.id |
| nome | VARCHAR(150) | NOT NULL |
| email | VARCHAR(255) | NOT NULL, UNIQUE |

### 3.3. aprovadores

Representa os usuários da Moura responsáveis pela análise documental. Não há vínculo direto com fornecedores ou atribuição de pedidos a aprovadores neste escopo.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| nome | VARCHAR(150) | NOT NULL |
| email | VARCHAR(255) | NOT NULL, UNIQUE |

As tabelas de usuários fornecedores e aprovadores são separadas, conforme [ADR-001](decisoes/001-modelagem-usuarios.md). Não existe tabela de perfil nem entidade comum de autenticação no modelo atual. A necessidade de credenciais será decidida caso seja implementada autenticação real.

### 3.4. paises_origem

Catálogo de países de origem, com indicador utilizado para calcular a obrigatoriedade do certificado de origem.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| nome | VARCHAR(100) | NOT NULL, UNIQUE |
| america_do_sul | BOOLEAN | NOT NULL |

Não há coluna de código ISO nem tabela de continentes.

### 3.5. pedidos_compra

Representa um pedido de compra associado a uma empresa e a um país de origem.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| n_pedido | VARCHAR(20) | PK |
| fornecedor_id | BIGINT | NOT NULL, FK → fornecedores.id |
| pais_origem_id | BIGINT | NOT NULL, FK → paises_origem.id |
| modal | ENUM | NOT NULL |
| estado | ENUM | NOT NULL, DEFAULT 'PENDENTE' |
| data | DATE | NOT NULL |

O número é tratado como identificador textual, não como quantidade. Assume-se que é único no contexto do protótipo.

O atributo estado registra a situação geral do pedido. Não existe tabela separada de estados.

### 3.6. tipos_documento

Catálogo de tipos documentais admitidos pelo sistema.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| codigo | VARCHAR(20) | NOT NULL, UNIQUE |
| nome | VARCHAR(100) | NOT NULL |

| Código | Nome |
| --- | --- |
| INVOICE | Invoice (fatura comercial) |
| PACKING_LIST | Packing List (lista de volumes) |
| BL | Bill of Lading |
| AWB | Air Waybill |
| CO | Certificado de Origem |

### 3.7. documentos

Representa o documento lógico de um tipo em um pedido, independentemente de quantos arquivos foram enviados.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| n_pedido | VARCHAR(20) | NOT NULL, FK → pedidos_compra.n_pedido |
| tipo_documento_id | BIGINT | NOT NULL, FK → tipos_documento.id |

Restrição composta: UNIQUE (n_pedido, tipo_documento_id).

O seed cria um registro para cada um dos cinco tipos por pedido, incluindo os opcionais. Não existe atributo persistido de obrigatoriedade nem de estado individual: ambos são derivados pelas regras de negócio.

### 3.8. versoes_documento

Representa um envio individual. Cada nova versão aponta para um arquivo próprio, sem sobrescrever envios anteriores.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| documento_id | BIGINT | NOT NULL, FK → documentos.id |
| numero_versao | INTEGER | NOT NULL, positivo |
| nome_arquivo | VARCHAR(255) | NOT NULL |
| caminho_arquivo | VARCHAR(500) | NOT NULL, UNIQUE |
| tamanho_bytes | BIGINT | NOT NULL, positivo |
| enviado_por | BIGINT | NOT NULL, FK → usuarios_fornecedor.id |
| enviado_em | TIMESTAMPTZ | NOT NULL |

Restrição composta: UNIQUE (documento_id, numero_versao).

As versões começam em 1 e crescem sequencialmente por documento. O timestamp registra o momento do envio; o número identifica a ordem das versões sem depender de timestamps.

O caminho é relativo ao diretório de armazenamento e gerado pelo backend. Ver [ADR-003](decisoes/003-armazenamento-pdfs.md).

### 3.9. decisoes

Registra o resultado da análise de uma versão específica.

| Campo | Tipo | Restrições |
| --- | --- | --- |
| id | BIGINT | PK |
| versao_documento_id | BIGINT | NOT NULL, UNIQUE, FK → versoes_documento.id |
| aprovador_id | BIGINT | NOT NULL, FK → aprovadores.id |
| resultado | ENUM | NOT NULL |
| motivo | TEXT | NULL permitido em aprovação |
| decidido_em | TIMESTAMPTZ | NOT NULL |

Cada versão recebe zero ou uma decisão. A rejeição exige motivo não nulo e não composto somente por espaços. A justificativa de aprovação é opcional.

Exemplo de restrição a ser refletida na migration:

```sql
CHECK (
    resultado <> 'REJEITADO'
    OR (motivo IS NOT NULL AND btrim(motivo) <> '')
)
```

O backend deve também rejeitar justificativas contendo apenas caracteres de espaço em branco (por exemplo, após trim no código).

## 4. Tipos enumerados

Os nomes dos tipos físicos no PostgreSQL serão definidos na migration, mantendo os conjuntos de valores abaixo.

| Atributo | Valores |
| --- | --- |
| pedidos_compra.modal | MARITIMO, AEREO, RODOVIARIO |
| pedidos_compra.estado | PENDENTE, EM_ANALISE, APROVADO, REJEITADO |
| decisoes.resultado | APROVADO, REJEITADO |

O estado de um documento não é uma coluna adicional: sem versão, PENDENTE; última versão sem decisão, EM_ANALISE; última versão com decisão, o resultado dessa decisão.

## 5. Integridade e transações

- O banco garante unicidade, existência das referências e cardinalidade máxima de uma decisão por versão.
- Não permitir operações funcionais que apaguem ou sobrescrevam versões e decisões históricas. Evitar exclusão em cascata que destrua esse histórico.
- A FK enviado_por garante que o autor seja um usuário fornecedor, mas não garante que ele pertença ao fornecedor do pedido. Esta validação é obrigatória no backend.
- O backend deve verificar estado e versão atual antes de registrar envio, reenvio ou decisão; somente o perfil autorizado pode executar a operação.
- Recalcular pedidos_compra.estado na mesma transação SQL de cada envio, reenvio ou decisão, considerando somente documentos obrigatórios.
- Serializar alterações concorrentes do mesmo pedido (por exemplo, bloqueando a linha do pedido dentro da transação) para evitar versões duplicadas, decisões concorrentes e estado geral divergente.
- A persistência de arquivos não participa da transação SQL; ver as medidas de compensação no [ADR-003](decisoes/003-armazenamento-pdfs.md).
- Criar índices úteis para chaves estrangeiras e consultas frequentes, especialmente pedidos por fornecedor; evitar índices redundantes já cobertos por PK ou UNIQUE. A seleção final de índices será feita na implementação.

## 6. Inicialização e evolução

A primeira migration do Alembic deve criar as nove tabelas, tipos e restrições. Evoluções devem gerar novas migrations versionadas, não alterar migrations já aplicadas nem depender de create_all no startup.

O seed deve carregar o catálogo, países, fornecedores, usuários, aprovadores e pedidos fictícios, de forma idempotente. Se incluir versões com decisões, os PDFs correspondentes precisam existir no volume e o estado geral deve corresponder às regras.

Os cenários de demonstração encontram-se em [Requisitos](requisitos.md).

## 7. Referências

- [Requisitos e regras de negócio](requisitos.md)
- [ADR-001 — Separação dos usuários](decisoes/001-modelagem-usuarios.md)
- [ADR-002 — Versionamento de documentos](decisoes/002-versionamento-documentos.md)
- [ADR-003 — Armazenamento de PDFs](decisoes/003-armazenamento-pdfs.md)
