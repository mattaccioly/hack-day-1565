# Roteiro do pitch (6 min) — em construção

## Bloco "o modelo funciona" (~20 s, depois da demo)
**Slide:** três números grandes, lado a lado.

| 81% | 95,9% | 1,3 min |
|---|---|---|
| das previsões com erro de até 2 min no script oficial (a linha de base dos organizadores faz 40%) | quando o ônibus está a até 5 min — acima da meta de 90% da Prefeitura | de erro médio, o indicador do Anexo I (a regra de bolso erra 2,8 min) |

**Fala:** "O cidadão quer saber quando sair de casa. Quando o ônibus está a até 5 minutos, a gente acerta em 96% das vezes, acima da meta da Prefeitura. No geral, 81% das previsões erram menos de 2 minutos, o dobro da linha de base. E isso foi medido num dia que o modelo nunca viu: treinamos com três sábados e testamos no quarto."

**Se perguntarem do que falta:** "Os 10 pontos até a meta estão nas previsões de 10 a 20 minutos. Com o histórico de sábados que a API da Prefeitura guarda, esse número sobe: o histórico é a feature mais importante do modelo."

## Ideia (Igor, 14h09): vídeo-resumo das duas jornadas — além dos itens obrigatórios
1. **Metodologia (resumo):** dados da SMTR (GPS + GTFS) → perfil histórico por trecho → correção ao vivo (HistGB) → detecção de eventos → agente de triagem → decisão do operador. Treino em 2 sábados, teste cego no terceiro.
2. **Resultados gerais do modelo:** 81% com erro ≤ 2 min no script oficial (linha de base: 40%); 95,9% quando o ônibus está a até 5 min; erro médio de 1,3 min; 10 modelos comparados.
3. **Caso de uso — usuário final (passageiro):** rotina salva → "saia em X min" com faixa → alerta aprovado chega com alternativa.
4. **Caso de uso — Secretaria (COM Rio):** evento detectado → agente consulta ferramentas e recomenda → operador aceita/ajusta/rejeita → decisão registrada → indicadores.
Pode servir como o vídeo de até 60 s do README (versão curta) e como abertura do pitch (versão longa).

## A fazer (Igor, 14h15): descrição da metodologia com a figura do pipeline
- Partir da figura do pipeline que o Matheus fez (artefato) e escrever a descrição da metodologia ao lado.
- Na figura, sinalizar as **bases extras**:
  - para **treinar o modelo**: histórico de sábados da API da SMTR (`modelagem/coleta/`), GTFS (intervalos programados), chegadas calculadas com o script oficial;
  - para os **alertas**: contexto externo (Alerta Rio/chuva, COR, dados.rio, Open-Meteo, Fogo Cruzado) e as decisões anteriores do operador.
- Usar no README (seção Arquitetura) e no vídeo-resumo (bloco "Metodologia").


**Faixa (15h20):** "8 em cada 10 vezes, o ônibus chega dentro da faixa que mostramos — medido em sábados que o modelo nunca viu" (conformal de 80%: cobertura real 79,4%, faixa média de 3,9 min).
