# Preparação do deploy

Destino proposto: **Vercel + Railway + Supabase**. A configuração Railway está em `infra/railway.json`; veja responsabilidades, pendências e ordem de integração em [STACK.md](STACK.md).

A imagem executa `monitor_rt.api:app` com Python 3.12 e um processo Uvicorn. A rede pode ser carregada do Supabase com `REDE_FONTE=supabase`; o cache GTFS/histórico gerado no build continua disponível com `REDE_FONTE=arquivos`. Os arquivos de infraestrutura ficam separados das frentes que estão implementando agentes e telas.

## Rodar com Docker

Pré-requisito: Docker Engine ou Docker Desktop com Compose instalado e em execução. Comandos a partir da raiz do repositório:

```bash
git submodule update --init --recursive
# Apenas se .env ainda não existir:
cp -n .env.example .env
# Preencha as chaves necessárias no .env.
docker compose -f infra/compose.yaml up --build -d --wait
curl --fail http://localhost:8001/health
```

Swagger: <http://localhost:8001/docs>. As fontes ao vivo precisam de saída HTTPS; o replay usa os dados locais. O build não chama APIs externas, mas baixa a imagem Python e as dependências.

```bash
docker compose -f infra/compose.yaml logs --tail=100 api
docker compose -f infra/compose.yaml exec api python -m monitor_rt.test_smoke
docker compose -f infra/compose.yaml down
```

O teste de smoke existente também pode consultar fontes externas; falhas nessas fontes devem ser distinguidas das verificações de replay. `down` preserva o volume; `down -v` apaga os dados persistidos.

## Escolher o provedor depois

Configure contexto de build na raiz, Dockerfile `infra/Dockerfile`, health check HTTP `/health` e uma única réplica. O provedor precisa fazer checkout recursivo do submódulo `builders-day-rio` antes do build. A porta padrão é 8001; o comando de início também aceita `PORT` definido pelo provedor. Em plataformas que não leem o `HEALTHCHECK` Docker, configure a checagem HTTP no painel.

Cadastre `ANTHROPIC_API_KEY`, `FOGO_CRUZADO_EMAIL` e `FOGO_CRUZADO_PASSWORD` como segredos de execução conforme os módulos usados. Não envie `.env` para o build: ele é excluído por `.dockerignore`. Credenciais Fogo Cruzado são opcionais para a API atual.

No Compose, a porta fica em `127.0.0.1:8001`. Para uma máquina de demonstração acessível na rede:

```bash
BIND_ADDRESS=0.0.0.0 HOST_PORT=8001 docker compose -f infra/compose.yaml up -d --wait
```

Para um link público com HTTPS, configure o domínio e o proxy do provedor escolhido.

## Integração com as frentes em andamento

- A triagem usa PostgreSQL Supabase quando `DATABASE_URL` está definida. O volume `runtime` só é necessário para arquivos locais; se optar por SQLite no desenvolvimento, configure `TRIAGEM_DB=/app/runtime/triagem.db`.
- Os caches do monitor ficam na imagem, fora do volume; cada build os refaz com os dados e código atuais. Não monte um volume sobre `monitor_rt/cache`.
- Mantenha um worker e uma réplica enquanto relógio/replay e caches estiverem em memória. Antes de escalar, essa coordenação deve ir para armazenamento compartilhado.
- Novas dependências dos agentes precisam ser incorporadas ao build quando seus módulos forem integrados. Hoje o arquivo instalado é `monitor_rt/requirements.txt`.
- Os roteadores e as telas precisam estar incluídos em `monitor_rt/api.py` pelo responsável da plataforma. O Docker não faz essa integração.

Referências: [Dockerfile e health checks](https://docs.docker.com/reference/dockerfile/) e [precedência de variáveis no Compose](https://docs.docker.com/compose/how-tos/environment-variables/envvars-precedence/).

## Validação desta preparação

Em 28/11/2026, passaram as verificações de sintaxe Python, shell e YAML, a geração de cache do zero em diretório temporário (494 linhas, 7.694 pontos e 17.128 trechos calibrados) e `monitor_rt.test_smoke`, incluindo `/health` e replay. Esses testes usaram um ambiente temporário com Python 3.13; a imagem usa 3.12.

Docker não estava instalado na máquina de preparação. O build da imagem, a inicialização pelo Compose e o health check dentro do container ainda precisam ser executados em uma máquina com Docker antes de considerar o deploy validado. Nenhum serviço público foi criado.

## Banco e autenticação

As tabelas e políticas estão aplicadas no Supabase conectado. Configure as variáveis de `.env.example` no Railway. Login, cadastro, saída e recuperação estão em `/conta`; a página usa apenas a chave pública. As telas devem enviar o `access_token` da sessão em `Authorization: Bearer ...` ao consultar a fila ou executar ações de operador. A configuração de domínios e a promoção de operadores estão em [STACK.md](STACK.md).

O verificador `python -m infra.verificar_supabase` passou com conexão PostgreSQL real: login, isolamento entre duas contas, bloqueio de promoção do próprio papel, rotas protegidas e gravação/leitura de evento, triagem, ferramenta, cartão, alerta e decisão. As contas e os registros temporários foram removidos ao final.

A base operacional da rede também possui importador e carregamento pelo Supabase. Consulte a seção de transferência em [STACK.md](STACK.md) para atualizar versões e distinguir essa base dos arquivos brutos de GPS e avaliação.
