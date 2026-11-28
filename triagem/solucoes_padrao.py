"""Tabela de soluções padrão dos casos críticos (docs/PIPELINE.md, "Casos críticos: a solução já vem pronta").

PROPOSTA INICIAL, A VALIDAR COM QUEM OPERA. É o ponto de partida quando ainda não há casos parecidos
em `acoes`; à medida que o operador decide, os casos parecidos passam a guiar a proposta.
O sistema só registra a decisão: nada aqui é despachado.

Os textos de alerta são modelos com campos {servico}, {destino}, {ponto} (até 200 caracteres depois
de preenchidos). Só o primeiro sinal tem detector implementado (tarefa 2.5); os outros ficam como
dado para quando houver detector.
"""
from __future__ import annotations

VEICULO_PARADO_COM_LENTIDAO = "veiculo_parado_com_lentidao"

SOLUCOES_PADRAO: dict[str, dict] = {
    VEICULO_PARADO_COM_LENTIDAO: {
        "sinal": "Veículo parado há muito tempo no meio do trajeto, com lentidão em todo o sentido",
        "leitura": "Incidente na via",
        "envio": "Agente de trânsito no local",
        "alerta_publico": (
            "Linha {servico} sentido {destino}: trânsito retido perto de {ponto}. "
            "Espere atraso nas próximas viagens."
        ),
        "tipo_evento": "atraso",
    },
    "veiculo_parado_sem_lentidao": {
        "sinal": "Veículo parado há muito tempo, sem lentidão ao redor",
        "leitura": "Quebra do veículo",
        "envio": "Reboque",
        "alerta_publico": "Linha {servico} sentido {destino}: um ônibus parou perto de {ponto}. Aguarde o próximo.",
        "tipo_evento": "atraso",
    },
    "varias_linhas_fora_do_tracado": {
        "sinal": "Várias linhas fora do traçado no mesmo trecho",
        "leitura": "Via interditada",
        "envio": "Agente de trânsito + desvio operacional comunicado",
        "alerta_publico": "Linha {servico} em desvio perto de {ponto}. O ponto pode não ser atendido.",
        "tipo_evento": "desvio",
    },
    "seguranca_perto_do_tracado": {
        "sinal": "Ocorrência de segurança perto do traçado, com transporte afetado",
        "leitura": "Risco a pessoas",
        "envio": "Operador avalia desvio ou suspensão",
        "alerta_publico": "",  # alerta só depois da decisão do operador
        "tipo_evento": "desvio",
    },
    "chuva_ou_alagamento": {
        "sinal": "Zona crítica de chuva ou alagamento",
        "leitura": "Corredor comprometido",
        "envio": "Reforço de frota em linhas paralelas",
        "alerta_publico": "Chuva forte na região: a linha {servico} pode atrasar.",
        "tipo_evento": "atraso",
    },
    "viagem_nao_saiu_repetida": {
        "sinal": "Viagem que não saiu, repetida na mesma linha",
        "leitura": "Falta de frota da operadora",
        "envio": "Acionar a operadora + reforço",
        "alerta_publico": "Linha {servico}: viagens não saíram no horário. Intervalo maior que o normal.",
        "tipo_evento": "viagem_nao_saiu",
    },
}


def solucao(sinal: str) -> dict:
    return SOLUCOES_PADRAO[sinal]
