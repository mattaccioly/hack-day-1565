# Já Chego — DESIGN.md (manual para o front-end) · v3 Prefeitura + letreiro

Canvas com marca, manual e protótipos: https://claude.ai/artifact/KvtKo4STBQB5vugcqWWpKL
Símbolo nesta pasta: `simbolo.svg` (fundo branco), `simbolo-sobre-azul.svg`, `icone-app.svg`.

## Ideia
Interface no padrão do **manual da Prefeitura do Rio** (branco e azul).
Tudo que é do ônibus (linha, destino, minutos ao vivo) fala como o **letreiro**: âmbar, fonte de pontos, sobre azul.
Símbolo: relógio azul, ponteiro do minuto âmbar, veículo de frente às 6 h (ônibus, BRT e VLT).
**Proibido fundo escuro** (preto/azul-marinho). Fundos permitidos: branco, névoa, azul Prefeitura.

## Cores
```css
:root{
  --branco:#FFFFFF;   /* fundo principal */
  --nevoa:#EEF4FA;    /* fundo de apoio */
  --azul:#004B87;     /* Azul Prefeitura, ref. Pantone 7693C: marca, títulos, botões, fundo do letreiro */
  --ciano:#05C3DE;    /* ref. Pantone 311C: fios e destaques. NUNCA texto sobre branco */
  --ambar:#FFB21A;    /* SÓ texto do letreiro, sempre sobre --azul */
  --texto:#1C2E40; --texto-2:#4F6275; --linha:#D5E1EC;
  --ok:#1E7A4C; --atrasando:#A15C00; --atrasado:#C2410C; --nao-saiu:#6B7785;
}
::selection{background:var(--ciano);color:var(--azul)}
```
Hex do 7693C/311C são aproximações (o PDF oficial não abriu); conferir se alguém tiver o manual.

## Fontes
```html
<link href="https://fonts.googleapis.com/css2?family=Saira:wdth,wght@50..125,400..800&family=Outfit:wght@400..800&family=Doto:wght@600..900&display=swap" rel="stylesheet">
```
- **Saira Condensed**: `font-family:Saira; font-stretch:72%; font-weight:800; text-transform:uppercase` — marca, títulos, minutos (cor --azul).
- **Cera Pro** é a fonte do manual da Prefeitura (paga). No protótipo: `font-family:'Cera Pro', Outfit, sans-serif`. Números com `font-variant-numeric: tabular-nums`.
- **Doto 900**: SÓ no letreiro. `background:var(--azul); color:var(--ambar); text-shadow:0 0 10px rgba(255,178,26,.45); letter-spacing:.04em`.

## Regras anti "cara de IA"
- Sem rótulo pequeno em maiúsculas acima de título; sem numeração 01/02/03; sem emoji ou ●▲■.
- Status = bolinha + palavra colorida. Navegação por palavras (Ponto · Rotas · Alertas · Rotina), aba ativa com fio azul de 3 px.
- Sem gradiente, sem cartões iguais em grade, sem barra colorida na lateral, sem "cards de KPI" (números dentro de frase).
- Ícone só quando necessário, desenhado em SVG com traço 2 px.

## Componentes
- **Linha de chegada**: chip letreiro (linha + destino) + status embaixo; minutos Saira 52 px azul à direita + "MIN" 15 px.
- **Alerta**: faixa névoa com bolinha laranja; tela com título Saira azul, evidência em texto comum, rota em linha do tempo.
- **Botão principal**: pílula azul, texto branco, 52 px. Secundário: texto azul sublinhado. Toque mínimo 44 px.
