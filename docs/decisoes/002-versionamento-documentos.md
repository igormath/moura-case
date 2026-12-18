# ADR-002 — Separação de documentos, versões e decisões

- **Requisitos relacionados:** RN-02, RN-03, RN-04, RF-03 a RF-06; seções 4.2, 4.3 e 5 do case

## Contexto

Cada pedido requer determinados tipos de documento. Um fornecedor pode reenviar um documento após rejeição, sem apagar ou sobrescrever o PDF anterior ou a decisão associada. O aprovador decide sobre o arquivo efetivamente analisado.

A modelagem inicial cogitava criar um novo registro na tabela documentos a cada reenvio. Isso poderia representar o histórico, mas misturaria a identidade do documento lógico com a identidade de cada arquivo enviado.

## Alternativas consideradas

1. Uma tabela de documentos com um registro por envio, contendo arquivo e decisão.
2. Documento lógico separado das versões, com campos de decisão na própria versão.
3. Entidades separadas para documento lógico, versão e decisão.

As alternativas 1 e 2 podem preservar histórico quando adequadamente restringidas. Optou-se pela terceira por representar explicitamente as responsabilidades de cada entidade e distinguir o envio da análise.

## Decisão

- documentos representa um tipo documental para um pedido e possui UNIQUE(n_pedido, tipo_documento_id).
- versoes_documento representa cada envio, com número sequencial por documento, metadados do PDF, autor e timestamp. UNIQUE(documento_id, numero_versao).
- decisoes representa a análise de uma versão, com aprovador, resultado, motivo e timestamp. UNIQUE(versao_documento_id), limitando a uma decisão por versão.

O seed cria os cinco documentos lógicos por pedido, inclusive opcionais. Um documento sem versões permanece pendente, sem necessidade de uma versão fictícia.

| Situação da versão atual | Estado individual |
| --- | --- |
| Não existe versão | PENDENTE |
| Existe versão, sem decisão | EM_ANALISE |
| Decisão de aprovação | APROVADO |
| Decisão de rejeição | REJEITADO |

Não persistir um estado individual redundante. A situação geral do pedido é persistida em pedidos_compra.estado e recalculada com base nos documentos obrigatórios, conforme RN-04.

## Exemplo

| Documento lógico | Versão | PDF | Decisão |
| --- | --- | --- | --- |
| Invoice do pedido 4500012589 | 1 | invoice_original.pdf | Rejeitada: valor divergente |
| Invoice do pedido 4500012589 | 2 | invoice_corrigida.pdf | Aprovada |

Há um documento lógico, duas versões e duas decisões. O reenvio não altera nenhum registro anterior. A versão 2 é a atual; ambas continuam consultáveis.

## Consequências

- Histórico completo de arquivos, autores, decisões e justificativas é preservado.
- A versão pode existir sem decisão e receber apenas uma posteriormente.
- Exige mais relacionamentos/consultas do que concentrar os dados em uma única tabela.
- A unicidade protege contra versões com o mesmo número e decisões duplicadas, mas o backend também deve validar transições, versão atual, autorização e concorrência.
- A criação de versão ou decisão e a atualização da situação geral devem compartilhar a mesma transação SQL, com serialização das operações sobre o mesmo pedido.
- Não disponibilizar operações para apagar ou sobrescrever versões e decisões existentes. Evitar cascatas que destruam histórico.
- Rejeição exige justificativa; justificativa de aprovação será opcional, conforme interpretação da regra 4.2.

### Evolução possível

Caso o negócio passe a exigir múltiplos níveis de aprovação ou revisão de decisões, será necessário evoluir o modelo e suas restrições de maneira explícita. A cardinalidade atual de uma decisão por versão atende ao fluxo do case.

## Referências

- [Requisitos e regras de negócio](../requisitos.md)
- [Modelo de dados](../banco-de-dados.md)
- [ADR-003 — Armazenamento de PDFs](003-armazenamento-pdfs.md)
