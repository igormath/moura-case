# ADR-007 — Autorização e isolamento de fornecedores

**Status:** Aceito.

A seleção de demonstração identifica a conta fictícia utilizada. O FastAPI
decide quais ações e recursos essa conta pode acessar. Há duas roles fixas,
`FORNECEDOR` e `APROVADOR`, sem tabela de perfis. O backend consulta a conta
a cada requisição protegida e obtém do PostgreSQL o vínculo atual com a
empresa. A autorização ignora vínculos enviados pelo cliente.

## Política e aplicação

- `get_current_user` extrai o Bearer via `HTTPBearer`, valida o JWT e recupera
  uma identidade tipada independente dos modelos ORM.
- `require_fornecedor` e `require_aprovador` exigem a role da operação.
  As duas roles podem consultar os recursos dentro do respectivo escopo.
  Os endpoints de escrita deverão combinar role, propriedade e regras de
  negócio de cada ação antes de efetuar alterações.
- `pedidos_visiveis` inclui na consulta SQL a restrição pelo fornecedor do
  usuário. Aprovadores podem consultar todos os pedidos. Perfis sem
  autorização expressa recebem escopo vazio.
- As consultas diretas combinam o identificador com o escopo. Documentos
  apontam para pedidos, versões para documentos e decisões para versões.
  A checagem para futuros downloads deve passar pela versão acessível antes
  de usar o caminho privado do PDF.
- Credencial ausente, inválida, expirada ou sem usuário correspondente retorna
  401 com `WWW-Authenticate: Bearer`. Role incompatível com a operação retorna
  403. Recurso ausente ou fora do escopo retorna 404 em ambos os casos.
  Indisponibilidade do PostgreSQL retorna 503.

A fase implementa e exercita a política com consultas internas. A aceitação
exige testar coleções, acesso direto, histórico, roles cruzadas, mudança de
vínculo, remoção de identidade e indisponibilidade do banco. Os endpoints
funcionais de pedidos e documentos serão implementados posteriormente.
