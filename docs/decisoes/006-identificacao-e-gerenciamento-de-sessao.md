# ADR-006 — Identificação e gerenciamento de sessão

**Status:** Aceito.

O case permite selecionar identidades fictícias sem credenciais. A API consulta
`usuarios_fornecedor` ou `aprovadores` para emitir um token. Essa seleção simula
a identificação e não comprova a identidade real de quem a utiliza.

## Alternativas

Identificação direta por parâmetros do cliente deixaria os atributos de acesso
sob controle do navegador. Sessões centralizadas exigiriam armazenamento e
gerenciamento adicionais. Keycloak ou outro provedor OIDC viabilizaria
autenticação real e gestão de credenciais, com custo de infraestrutura acima do
necessário para esta demonstração. A opção adotada usa JWT com PyJWT e as
identidades existentes no PostgreSQL.

## Token e chave

Usamos HS256 porque o FastAPI é o único emissor e verificador. A lista de
algoritmos permitidos contém somente HS256. O token contém seis claims.

| Claim | Conteúdo |
| --- | --- |
| `sub` | Identidade composta `fornecedor:<id>` ou `aprovador:<id>`, evitando colisões entre tabelas |
| `role` | `FORNECEDOR` ou `APROVADOR`, derivada da categoria verificada no banco |
| `iss` | `moura-case` |
| `aud` | `moura-api` |
| `iat` | Emissão em segundos UTC desde a época Unix |
| `exp` | Expiração em segundos UTC, por padrão 60 minutos após a emissão |

O backend valida assinatura, claims, tempos e usuário atual. Vínculo com
fornecedor, nomes e e-mails ficam fora do token. O processo gera 32 bytes
aleatórios criptograficamente seguros na inicialização quando `JWT_SECRET_KEY`
está ausente. Uma configuração explícita deve conter ao menos 32 bytes,
sem espaço nas extremidades e com ao menos 16 valores de byte distintos.
Essas verificações descartam configurações obviamente inadequadas e a chave
configurada deve vir de um gerador seguro. O Compose usa um único worker.
Com a chave automática, reiniciar invalida os JWTs anteriores. Múltiplas
instâncias ou workers exigiriam uma chave compartilhada.

## BFF e navegador

O Next.js renderiza a página no servidor e usa duas rotas POST para iniciar
ou encerrar a sessão. O JWT entregue pela API é armazenado pelo BFF no cookie
`moura_session` com `HttpOnly`, `SameSite=Lax`, `Path=/` e `Expires` igual a
`exp`. O cookie é vinculado ao host, sem atributo `Domain`. Para HTTP local,
`Secure` fica desligado por padrão. Uma origem HTTPS sempre ativa `Secure`.
`HttpOnly` impede a leitura do cookie por JavaScript da página. A pessoa que
controla o navegador pode inspecionar o JWT nas ferramentas de desenvolvedor.
O servidor Next.js recupera o JWT do cookie e o encaminha ao FastAPI no
cabeçalho `Authorization: Bearer`.
As respostas de sessão e a renderização dinâmica usam políticas sem cache.

Os dois POSTs exigem que `Origin` corresponda à origem configurada em
`SESSION_ORIGIN`, com padrão `http://localhost:3000`. Origem ausente,
`null` ou divergente recebe 403. A comparação não usa `Host` nem cabeçalhos de
proxy para decidir qual origem aceitar. O controle evita mutações a partir de
outros sites no fluxo de navegador. Ele pressupõe uma origem corretamente
configurada e não protege contra JavaScript malicioso na própria origem ou
contra clientes fora do navegador que enviam seus próprios cabeçalhos.

A sessão é stateless. O logout remove o cookie do navegador. Uma cópia
já obtida do JWT pode permanecer válida até expirar. Não há refresh token
nem revogação individual. Para produção, remover ou desativar os endpoints
de demonstração e de seleção no BFF. Um provedor OIDC, como Keycloak, pode
fornecer a identidade real para mapeamento aos usuários internos, mantendo
as verificações de autorização do ADR-007.
