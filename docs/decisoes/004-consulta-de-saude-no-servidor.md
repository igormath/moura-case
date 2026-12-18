# ADR-004 — Consulta de saúde no servidor Next.js

A página inicial demonstra a integração com a API e o PostgreSQL. O servidor
Next.js consulta `GET /health` em tempo de requisição pela rede do Compose,
com limite de tempo e sem cache. O navegador recebe o resultado no HTML.
Essa decisão mantém o endereço interno da API no servidor, evita a necessidade
de CORS para a página inicial e permite compilar o frontend antes de iniciar
a API. Em caso de indisponibilidade, a página exibe o estado da conexão.
