"""Dados de exemplo da linha 371 no formato do contrato (tudo com simulado: true).

Uso: python3 -m triagem.seed   (limpa o banco antes; rodar 2x dá o mesmo estado)
"""
from __future__ import annotations

import json
import os

from . import db

PONTO_ALBANO = "4124O00003C0"

EVENTOS = [
    {"id_evento": "ev-0001", "detectado_em": "2026-01-03T14:08:40Z", "tipo": "buraco", "servico": "371",
     "id_veiculo": "", "stop_id": PONTO_ALBANO,
     "descricao": "Intervalo de 31 min no ponto Albano, sentido Praça Seca. A mediana da última hora é 9 min.",
     "evidencia": "gps.jsonl.gz: passagens de SA-00412 às 13:37:10Z e de SA-01877 às 14:08:22Z neste ponto",
     "confianca": 0.72, "modelo_detector": "regra-intervalo-v1", "simulado": True},
    {"id_evento": "ev-0002", "detectado_em": "2026-01-03T14:05:12Z", "tipo": "comboio", "servico": "371",
     "id_veiculo": "SA-00933", "stop_id": PONTO_ALBANO,
     "descricao": "Dois veículos da mesma linha com 50 s de diferença no mesmo ponto.",
     "evidencia": "gps.jsonl.gz: SA-00933 às 14:04:22Z e SA-01204 às 14:05:12Z",
     "confianca": 0.81, "modelo_detector": "regra-intervalo-v1", "simulado": True},
    {"id_evento": "ev-0003", "detectado_em": "2026-01-03T14:02:00Z", "tipo": "desvio", "servico": "371",
     "id_veiculo": "SA-00087", "stop_id": "",
     "descricao": "Veículo a mais de 300 m do traçado n2a4 por 4 minutos seguidos.",
     "evidencia": "gps.jsonl.gz: 16 registros de SA-00087 entre 13:58:01Z e 14:02:00Z",
     "confianca": 0.55, "modelo_detector": "distancia-ao-shape-v2", "simulado": True},
    {"id_evento": "ev-0004", "detectado_em": "2026-01-03T14:06:30Z", "tipo": "atraso", "servico": "371",
     "id_veiculo": "SA-01204", "stop_id": PONTO_ALBANO,
     "descricao": "Veículo SA-01204 parado há 14 min no meio do trajeto, com lentidão em todo o sentido Praça Seca.",
     "evidencia": "gps.jsonl.gz: 28 registros de SA-01204 no mesmo trecho entre 13:52:30Z e 14:06:30Z",
     "confianca": 0.78, "modelo_detector": "regra-parado-v1", "simulado": True},
]

FERRAMENTAS = [
    {"nome": "estado_da_linha", "entrada": {"servico": "371"}, "resumo": "9 de 11 com traçado"},
    {"nome": "proximo_onibus", "entrada": {"stop_id": PONTO_ALBANO}, "resumo": "próximo em 18 min"},
]


def semear() -> dict:
    if db.USA_PG and "supabase" in db.DATABASE_URL and os.environ.get("SEED_CONFIRMAR_SUPABASE") != "1":
        raise SystemExit("seed apaga o banco: DATABASE_URL aponta para o Supabase. "
                         "Rode sem DATABASE_URL ou com SEED_CONFIRMAR_SUPABASE=1.")
    db.limpar()
    db.definir_agora("2026-01-03T14:10:00Z")
    for ev in EVENTOS:
        db.salvar_evento(ev)

    # Alerta 1: publicado pelo agente (supervisionado) e na lista "revisar".
    al1 = db.publicar_alerta({
        "id_evento": "ev-0001", "tipo": "buraco", "servico": "371", "stop_ids": [PONTO_ALBANO],
        "texto": "Linha 371 para Praça Seca com intervalo acima do normal. Próximo ônibus em cerca de 18 min.",
        "nivel_comunicacao": "ativo", "selo": "automatico", "simulado": True, "status": "ativo",
        "publicado_em": "2026-01-03T14:08:55Z", "proximo_onibus_min": 18,
    })
    # Alerta 2: confirmado por uma pessoa.
    db.publicar_alerta({
        "id_evento": "ev-0004", "tipo": "atraso", "servico": "371", "stop_ids": [PONTO_ALBANO],
        "texto": "Linha 371 para Praça Seca com atraso. Próximo ônibus em cerca de 6 min no ponto Albano.",
        "nivel_comunicacao": "generico", "selo": "confirmado", "simulado": True, "status": "ativo",
        "publicado_em": "2026-01-03T14:07:10Z", "proximo_onibus_min": 6,
    })

    comum = {"servico": "371", "simulado": True, "casos_parecidos": []}

    db.criar_cartao({
        **comum, "lista": "revisar", "id_alerta": al1, "id_evento": "ev-0001", "classe": "rotina",
        "tipo": "buraco", "modo": "supervisionado", "recomendacao": "avisar", "confianca_triagem": 0.86,
        "texto_sugerido": "Linha 371 para Praça Seca com intervalo acima do normal. Próximo ônibus em cerca de 18 min.",
        "justificativa": "Intervalo de 31 min contra mediana de 9. Qualidade do dado boa (9 de 11 com traçado).",
        "ferramentas_usadas": FERRAMENTAS, "solucao_proposta": None, "criado_em": "2026-01-03T14:08:55Z",
    })
    db.criar_cartao({
        **comum, "lista": "subiram", "id_evento": "ev-0003", "classe": "rotina", "tipo": "desvio",
        "modo": "assistido", "recomendacao": "avisar", "confianca_triagem": 0.62,
        "texto_sugerido": "Linha 371 pode estar fora do trajeto habitual perto de Praça Seca. Confira o ponto antes de sair.",
        "justificativa": "Um veículo fora do traçado por 4 min; nenhuma outra linha no trecho confirma. Confiança abaixo de 0,80: sobe para o operador.",
        "ferramentas_usadas": [{"nome": "estado_da_linha", "entrada": {"servico": "371"}, "resumo": "1 veículo fora do traçado n2a4"}],
        "solucao_proposta": None, "criado_em": "2026-01-03T14:09:20Z",
    })
    db.criar_cartao({
        **comum, "lista": "criticos", "id_evento": "ev-0004", "classe": "critico", "tipo": "atraso",
        "modo": "assistido", "recomendacao": "avisar", "confianca_triagem": 0.81,
        "texto_sugerido": "Linha 371 para Praça Seca com atraso por incidente na via. Próximo ônibus em cerca de 6 min no ponto Albano.",
        "justificativa": "Veículo parado há 14 min com lentidão em todo o sentido: leitura provável é incidente na via.",
        "ferramentas_usadas": FERRAMENTAS,
        "solucao_proposta": {
            "envio": "agente_de_transito",
            "local": "Trecho do ponto Albano, sentido Praça Seca",
            "alerta": "Linha 371 para Praça Seca com atraso por incidente na via. Próximo ônibus em cerca de 6 min no ponto Albano.",
            "origem": "tabela de soluções padrão (sem casos anteriores)",
        },
        "criado_em": "2026-01-03T14:09:40Z",
    })

    # Modos dos 5 tipos (limpar() já cria em assistido / teto supervisionado).
    db.registrar_feedback({"servico": "371", "stop_id": PONTO_ALBANO, "tipo": "nao_passou",
                           "enviado_em": "2026-01-03T14:07:45Z"})
    db.definir_agora(None)
    return {"alertas": db.listar_alertas(), "fila": db.listar_fila(), "modos": db.listar_modos()}


if __name__ == "__main__":
    estado = semear()
    print(f"banco: {db.DB_PATH}")
    print(json.dumps({
        "alertas": [a["id"] for a in estado["alertas"]],
        "fila": {k: [c["id"] for c in v] for k, v in estado["fila"].items()},
        "modos": {m["tipo"]: m["modo"] for m in estado["modos"]},
    }, ensure_ascii=False))
