# Regras do 1565 Builders Day — resumo do README oficial
Fonte: https://github.com/mattaccioly/builders-day-rio (README + mobilidade/README.md)

## Prazos e entrega
- **17:30**: enviar pelo formulário o link do **repositório PÚBLICO** + o **link do deploy**. Entregas progressivas valem (fica a última antes do prazo).
- 18:30: os 5 finalistas apresentam (**6 min, cortado no tempo**) + perguntas do júri.
- **Desclassifica**: commits/código anteriores às 10h de 28/11; deploy só em localhost; **resultado fixo no código apresentado como se fosse ao vivo**; scraping; tentar descobrir as datas reais ou buscar as chegadas na API.
- Um jurado de fora precisa testar o fluxo principal no próprio computador, **sem ajuda** do time.

## README obrigatório
Nome do time · Integrantes · Trilha · Problema (quem tem a dor, como resolve hoje, quanto custa) · Resumo · Arquitetura (como os agentes atuam, onde entra a decisão humana, como a IA foi usada para construir) · **O que veio pronto** · **Deploy: link + exemplo** (o que fazer, qual entrada usar, onde conferir o resultado) · Vídeo de até 60 s (opcional).

## Trilha Prefeitura: Monitor Inteligente da Mobilidade (Desafio 10, SMTR)
"A cidade sabe onde cada ônibus está. O passageiro no ponto não sabe quando o próximo chega."
| Nível | O que | Meta da Prefeitura |
|---|---|---|
| 1 | Previsão de chegada (veículo × ponto) | erro ≤ 2 min em 90% |
| 2 | Detector de eventos: atraso, viagem que não saiu, mudança de itinerário, comboio, buraco de intervalo (hora, linha, veículo, evidência) | alerta em ≤ 2 min |
| 3 | Agente de triagem (**modelo diferente** do detector): confiança, avisar ou não, texto. **Operador humano** aceita/rejeita/ajusta, e a decisão fica registrada | 85% de concordância IA × operador |
| Bônus | Feed GTFS-realtime | |

### Arquivos de entrega (no nosso repo)
- `previsoes-caso-adicional.csv` (226 pedidos, linha 371) — **obrigatório**
- `previsoes-caso-principal.csv` (42.480 pedidos, 300 linhas) — **obrigatório; pedido em branco = erro**
- `eventos.csv` (formato modelo-eventos.csv) — pesa
- `decisoes.csv` (formato modelo-decisoes.csv) — pesa
- Formato das previsões: `feita_em,id_veiculo,stop_id,chegada_prevista` (UTC; IDs como texto!)

### Referências de nota no caso principal
- Linha de base (script deles): 41,4% · regra de bolso de 1,3 min/ponto: 46,0%. **Abaixo de 46% = "ainda não está usando os dados".**
- Histórico: 3 sábados (3,6 M de registros, 222 mil chegadas) para treinar o tempo típico por trecho. Aprender por **linha × trecho × horário**, não por veículo.
- Regra de disponibilidade: um registro de GPS só pode ser usado se `datetime` < `feita_em` E `minuto_utc` < `feita_em`.

## Júri (cada critério de 1 a 5 × peso)
Impacto real ×6 (30) · Fluxo agêntico ×4 (20) · Produto ×3 (15) · Engenharia ×3 (15) · Ideia ×2 (10) · Apresentação ×2 (10). Desempate: impacto.
- Fluxo agêntico nota 5: o agente faz de ponta a ponta, cada decisão é rastreável e ele sabe quando chamar o humano.
- **Não conta**: chat em cima de um prompt, sequência fixa de prompts, IA que só gera o texto da tela.
- Na trilha Prefeitura, o usuário é **o cidadão e o servidor que opera o serviço**.

## Lembrete dos organizadores (15h34)
- Mobilidade e trilha Aberta concorrem aos **mesmos prêmios**, com os **mesmos seis critérios**. O exemplo de mobilidade no GitHub é só ponto de partida.
- **Impacto real (30) + fluxo agêntico (20) = metade da nota.** Na demo, mostrar: quem tem o problema, que tarefa o agente assume, quais ferramentas usa e o que decide pelo caminho.
- O júri precisa conseguir **abrir o produto, testar o fluxo de ponta a ponta** e entender como o resultado ajuda o usuário.
- Os outros 50: produto (15), engenharia (15), ideia (10), apresentação (10).
