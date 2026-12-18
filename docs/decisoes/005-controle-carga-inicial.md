# ADR-005 — Controle da carga inicial

## Contexto

O backend executa o seed de demonstração após aplicar as migrations, inclusive
em reinicializações. A carga precisa ser repetível após falhas e preservar os
dados alterados ou excluídos depois da primeira execução bem-sucedida.

## Alternativas consideradas

1. Inferir a conclusão pela presença de registros de demonstração. Uma exclusão
   legítima poderia ser interpretada como carga incompleta.
2. Inserir cada registro com tratamento de conflito. Isso evitaria duplicatas,
   mas voltaria a inserir registros excluídos.
3. Registrar a conclusão em um arquivo no volume de PDFs. O arquivo e os dados
   SQL poderiam divergir após uma interrupção.
4. Registrar a conclusão no PostgreSQL, na mesma transação dos dados iniciais.

## Decisão

A tabela técnica `cargas_iniciais` usa `codigo` como chave primária. O seed
tenta inserir `demonstracao-fase-2` com `ON CONFLICT DO NOTHING RETURNING codigo`.
A execução que obtém o código prepara os dados, grava os PDFs e confirma a
transação SQL. O marcador só se torna visível às demais transações quando os
dados iniciais também são confirmados.

Se outra execução tentar inserir o mesmo código enquanto a primeira transação
estiver aberta, a chave primária faz a segunda aguardar. Se a primeira
confirmar, a segunda encontra o conflito e encerra sem executar a carga. Se a
primeira reverter, a segunda pode inserir o marcador e prosseguir.

## Consequências

- Enquanto o marcador existir, novas execuções encerram antes de inserir dados
  ou gravar PDFs. Isso garante a idempotência da carga e preserva modificações
  e exclusões posteriores.
- Um rollback reverte o marcador e os dados SQL da tentativa, permitindo nova
  execução.
- Os PDFs são gravados antes da confirmação SQL e ficam fora da transação. Uma
  interrupção pode deixar arquivos órfãos. Em caso de commit incerto, os PDFs
  são preservados. Se uma nova tentativa encontrar o marcador ausente, pode
  reaproveitar PDFs idênticos e falha ao encontrar conteúdo divergente. A
  presença do marcador indica a conclusão da carga SQL e não verifica a
  disponibilidade posterior dos arquivos. [ADR-003](003-armazenamento-pdfs.md#comportamento-do-seed)

## Referências

- [Modelo de dados](../banco-de-dados.md)
- [Implementação do seed](../../backend/app/seed.py)
