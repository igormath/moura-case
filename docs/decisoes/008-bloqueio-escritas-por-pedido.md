# ADR-008 — Bloqueio pessimista para escritas do pedido

## Contexto

O estado geral é derivado dos documentos obrigatórios e persistido junto
com a criação da versão. Dois envios podem disputar o próximo número de
um documento ou calcular o estado geral usando alterações ainda invisíveis
em documentos diferentes do mesmo pedido.

## Decisão

Após autorizar, receber e validar o PDF, iniciar a transação de escrita
adquirindo `SELECT ... FOR UPDATE OF pedidos_compra` sobre a linha do pedido.
No isolamento padrão READ COMMITTED do PostgreSQL, a segunda operação
aguarda a primeira e as consultas seguintes passam a enxergar as versões
confirmadas. A transação preliminar de autorização termina antes da
validação do PDF. Depois do bloqueio, a aplicação revalida o vínculo e
consulta o estado vigente antes de gerar o número da versão e gravar o PDF.

O backend conserva a trava até o fim da transação que insere a versão e
atualiza o estado geral. O arquivo é gravado antes do commit e segue a
compensação do [ADR-003](003-armazenamento-pdfs.md). As restrições de
unicidade continuam como proteção final de integridade.

Toda futura escrita de versões ou decisões de um mesmo pedido precisa
seguir esse protocolo. A Fase 6 deve adquirir a trava antes de verificar a
versão e registrar uma aprovação ou rejeição. Pedidos diferentes usam
linhas diferentes e podem progredir independentemente.

## Alternativas consideradas

| Alternativa | Motivo para a escolha atual |
| --- | --- |
| Trava por documento | Protege a numeração individual, mas deixa o cálculo agregado sujeito a escritas simultâneas em outros documentos do pedido. |
| Somente UNIQUE na versão | Evita duplicidade de número, mas permite cálculos concorrentes do estado geral para documentos diferentes. |
| Isolamento serializável ou versão otimista do pedido | Pode coordenar a escrita com detecção de conflitos, porém exige tratamento de abortos e reexecução. Repetir uma operação que também grava arquivo traz decisões adicionais de compensação. |
| Trava distribuída ou fila | Adiciona infraestrutura ao lado de um banco que já fornece a trava necessária. |

## Consequências

Os envios do mesmo pedido aguardam em fila no PostgreSQL durante o trecho
de escrita. O recebimento e o parsing ficam fora desse trecho. A transação
SQL protege a versão e o agregado do pedido. A consistência do volume
continua dependendo da compensação e pode haver arquivos órfãos após
falhas com resultado incerto ou interrupções abruptas.

A estratégia é verificada com conexões PostgreSQL independentes. A suíte
disputa o mesmo documento pendente, o mesmo rejeitado e dois documentos
do mesmo pedido.
