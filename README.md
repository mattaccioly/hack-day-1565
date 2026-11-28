# (nome do projeto) — 1565 Builders Day

> Trilha: mobilidade urbana (Prefeitura do Rio)

## 🔗 Acesse
**App no ar:** <https://(preencher)>

## Exemplo de uso
1. (passo a passo do caminho feliz, ex.: "Pergunte: *Como chego da PUC à Central do Brasil saindo às 18h?*")
2. ...
3. Resultado esperado: ...

(gif ou print aqui)

## Resultados — Nível 1: previsão de chegada
Meta da Prefeitura: 90% das previsões com erro de até 2 minutos.

| Indicador | Linha de base dos organizadores | v1: tempo típico por trecho | **HistGB: v1 + correção ao vivo** |
|---|---|---|---|
| **Nota do script oficial nos 5 exemplos** (4.193 pedidos) | 40,3% | 77,1% | **81,3%** |
| **Teste cego na rede inteira, 21/11** (117.910 pedidos) | 47,0%¹ | 77,6% | **80,3%** |
| ↳ chegada em até 5 min | 67,9%¹ | 96,3% | **95,6%** |
| ↳ chegada de 5 a 10 min | 37,1%¹ | 80,6% | **81,1%** |
| ↳ chegada de 10 a 20 min | 35,4%¹ | 56,1% | **64,2%** |
| **Erro médio (min)** — indicador do Anexo I | 2,81¹ | 1,52 | **1,29** |
| Distância até a meta de 90% | −43 p.p. | −12 p.p. | **−10 p.p.** |

¹ Na rede inteira, a linha de base é a regra de bolso de 1,3 min por ponto que os organizadores dão como referência (46% no caso principal); o script oficial deles só tem resultado publicado para os 5 exemplos.
Modelos treinados com 07 e 14/11; 21/11 só usado no teste final (cego). Até 5 min o modelo já supera a meta de 90%; a linha 867 chega a 92,8%. O que falta para a meta está no horizonte de 10 a 20 min, onde mais histórico de sábados deve ajudar.

Detalhes, protocolo de validação e comparação de 10 modelos: [modelagem/README.md](modelagem/README.md).

## O problema
(1 parágrafo: quem sofre, com o quê)

## Como o agente funciona
- Ferramentas que o agente chama: ...
- Decisões que ele toma: ...
- (diagrama simples do fluxo)

## Stack e como rodar localmente
```bash
cp .env.example .env   # preencher as chaves
# comandos
```

## O que veio pronto
- Dados, GTFS, scripts de linha de base e de avaliação: [builders-day-rio](https://github.com/mattaccioly/builders-day-rio) (SMTR, Prefeitura do Rio de Janeiro)
- Skills do Claude Code `grill-me`, `grilling`, `prototype` e `handoff` ([mattpocock/skills](https://github.com/mattpocock/skills), MIT) e modelos de documentação do time (`docs/`), escritos antes das 10h, sem código
- Bibliotecas: (listar)

## Time
- Nome do time: ...
- Igor Peres — ...
- ...

---
Docs internos: [PRD](docs/PRD.md) · [Contratos](docs/CONTRACTS.md) · [Tarefas](docs/TASKS.md) · [Decisões](docs/DECISIONS.md) · [Regras do evento](docs/EVENTO.md)
