# Telas no Vercel (`/passageiro` e `/gestor`)

O Vercel serve só as telas (`web/`, estático, sem build). As APIs e os agentes continuam no backend FastAPI
(Railway), que precisa do cache do GTFS, do laço do relógio e do banco — não cabem numa função do Vercel.
O CORS do backend já é aberto (`*`), então as telas chamam o backend direto.

| Rota no Vercel | Quem usa | O que tem |
|---|---|---|
| `/passageiro` | cidadão, sem login | mapa em tela cheia com a linha, os ônibus e os pontos; busca "Para onde você vai?" com rotas comparadas; agente diz a hora de sair; alertas; "não passou" |
| `/gestor` | Secretaria, com entrada do operador | mapa da rede com os alertas por tipo + fila do agente de triagem; modos; indicadores e `decisoes.csv` |
| `/gestao`, `/operador` | links antigos | redirecionam para `/gestor` |

## Passo a passo

1. Pôr o link do backend em `web/assets/config.js`:
   ```js
   window.JACHEGO_API = "https://<servico>.up.railway.app";
   ```
2. Entrar no Vercel uma vez: `npx vercel login`.
3. Publicar a pasta `web/` (o `web/vercel.json` faz `/gestor` e `/passageiro` sem `.html`):
   ```bash
   npx vercel deploy web --prod --yes
   ```
   Pelo painel do Vercel (Git): **Root Directory = `web`**, Framework = Other, sem build command.

## Como as telas acham a API

- Abertas pelo próprio backend (Railway ou `uvicorn` local): mesmo endereço, o `config.js` é ignorado.
- Em `localhost`: sempre o servidor local.
- Em qualquer outro domínio (Vercel): o endereço de `assets/config.js`.
- `?api=https://...` no fim do link continua valendo para testes.

## Autenticação

O `/gestor` pede o nome do operador antes de abrir (a sessão fica no navegador e o nome vai em cada decisão
do `decisoes.csv`). Para a demo não há senha, de propósito: o júri precisa testar sozinho. O passo seguinte é trocar
essa tela pelo login do Supabase com papel de operador (branch `frente/supabase`), protegendo `/fila`, `/decisao`,
`/modos` e `POST /relogio` no backend. O `/passageiro` continua aberto.
