# ADR-001 — Separação dos usuários fornecedores e aprovadores

- **Requisitos relacionados:** RN-05; seção 4.4 do case

## Contexto

O protótipo possui dois grupos com responsabilidades distintas. Usuários fornecedores enviam documentos e visualizam apenas pedidos de sua empresa. Aprovadores da Moura visualizam os pedidos de todas as empresas e registram decisões de análise documental.

Embora ambos possuam nome e e-mail, as entidades têm vínculos e possíveis necessidades futuras diferentes. Uma empresa pode ter vários usuários; aprovadores não pertencem a empresas fornecedoras.

## Alternativas consideradas

1. Uma tabela usuarios com um atributo perfil e uma FK opcional para fornecedores.
2. Tabelas específicas de usuários fornecedores e aprovadores.
3. Uma identidade compartilhada para autenticação e entidades especializadas para cada categoria.

A alternativa 1 simplifica credenciais comuns e consultas de usuários, mas exige verificar a categoria do autor de cada operação. A alternativa 3 é adequada se houver necessidade de identidade centralizada, porém acrescentaria complexidade não exigida neste protótipo.

## Decisão

Adotar três tabelas:

- fornecedores: empresas fornecedoras;
- usuarios_fornecedor: usuários ligados a uma empresa por fornecedor_id;
- aprovadores: usuários internos da Moura, sem FK direta para fornecedores.

Não introduzir tabela de perfil ou entidade comum de autenticação nesta etapa.

A coluna versoes_documento.enviado_por referencia exclusivamente usuarios_fornecedor.id. A coluna decisoes.aprovador_id referencia exclusivamente aprovadores.id. A autoria da decisão está ligada à versão analisada, não diretamente ao pedido.

## Justificativa

A separação reflete os papéis do domínio, permite evoluções independentes e torna a integridade referencial da autoria mais direta. Por exemplo, futuros atributos de matrícula e departamento podem pertencer a aprovadores, enquanto idioma e vínculo comercial podem pertencer a usuários fornecedores.

Esses exemplos justificam a extensibilidade; não são funcionalidades obrigatórias nem deverão ser antecipadas na implementação.

## Consequências

- Uma empresa pode ter vários usuários sem duplicação de seus dados cadastrais.
- As FKs impedem que um registro de envio referencie a tabela de aprovadores ou que uma decisão referencie a tabela de usuários fornecedores.
- As FKs não autenticam o autor nem garantem que o usuário realmente pertença à empresa do pedido; o backend deve verificar identidade, perfil e propriedade do recurso.
- Atributos comuns, como nome e e-mail, existem em duas tabelas. A unicidade do e-mail é independente em cada uma; IDs também podem coincidir entre tabelas.
- Uma identidade de demonstração precisa identificar inequivocamente a categoria e o registro associados.
- Caso haja autenticação centralizada no futuro, poderá ser introduzida uma entidade comum de identidade sem descartar as entidades específicas do domínio.

## Referências

- [Requisitos e regras de negócio](../requisitos.md)
- [Modelo de dados](../banco-de-dados.md)
