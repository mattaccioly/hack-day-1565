"""Exporta o decisoes.csv do banco, no formato exato de modelo-decisoes.csv (tarefa 2.4).

Uso:
    python3 -m triagem.exportar --saida entregas/decisoes.csv [--eventos-ids entregas/eventos.csv]

Regras:
- Só decisões de uma pessoa nas listas "subiram" e "revisar". Operadores "agente" e "ensaio"
  ficam fora; cartão sem decisão e casos críticos (acoes.csv) também.
- aceitar/manter → aceitou; ajustar/corrigir → ajustou; rejeitar/retirar → rejeitou.
- Um id_evento por linha: vale a última decisão.
"""
from __future__ import annotations

import argparse
import csv
import sys
from typing import Any, Optional

from . import db

CABECALHO = [
    "id_evento", "avaliado_em", "modelo_triagem", "confianca_triagem", "recomendacao",
    "texto_sugerido", "justificativa", "decisao_humana", "operador", "decidido_em", "texto_final",
]
FORA_DO_CSV = {"agente", "ensaio"}
MODELO_SEM_TRIAGEM = "sem-triagem"


def _conf(v: Any) -> str:
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return ""


def _texto_final(d: dict, cartao: dict, alerta: Optional[dict]) -> str:
    """O texto que ficou valendo para o passageiro depois da decisão (vazio se nada saiu)."""
    escrito = (d.get("texto_final") or "").strip()
    sugerido = cartao.get("texto_sugerido") or ""
    acao, rec = d["acao"], cartao.get("recomendacao")
    if acao in ("ajustar", "corrigir"):
        return escrito or sugerido
    if acao == "aceitar":
        return "" if rec == "nao_avisar" else (escrito or sugerido)
    if acao == "manter":
        return (alerta or {}).get("texto") or sugerido
    if acao == "rejeitar":
        return escrito  # rejeitar um "não avisar" com texto do operador publica esse texto
    return ""  # retirar: o alerta saiu do ar


def linhas() -> list[dict]:
    decisoes = db._query(
        "SELECT * FROM decisoes WHERE decisao_humana IS NOT NULL AND lista IN ('subiram', 'revisar') "
        "ORDER BY seq"
    )
    ultima: dict[str, dict] = {}
    for d in decisoes:
        if (d.get("operador") or "").strip().lower() in FORA_DO_CSV or not (d.get("operador") or "").strip():
            continue
        ultima.pop(str(d["id_evento"]), None)  # reinsere para manter a ordem da última decisão
        ultima[str(d["id_evento"])] = d

    out = []
    for id_evento, d in ultima.items():
        cartao = db.get_cartao(d["id_cartao"], interno=True) or {}
        triagem = db.get_triagem(id_evento) or {}
        alerta = db.get_alerta(cartao["id_alerta"]) if cartao.get("id_alerta") else None
        recomendacao = cartao.get("recomendacao") or triagem.get("recomendacao") or ""
        # No "não avisar" o agente não sugere texto (como em modelo-decisoes.csv). O cartão guarda a
        # descrição do detector só para o operador ler na tela; ela não é sugestão do agente.
        sugerido = "" if recomendacao == "nao_avisar" else (cartao.get("texto_sugerido") or "")
        out.append({
            "id_evento": id_evento,
            "avaliado_em": triagem.get("avaliado_em") or cartao.get("criado_em") or "",
            "modelo_triagem": triagem.get("modelo_triagem") or MODELO_SEM_TRIAGEM,
            "confianca_triagem": _conf(cartao.get("confianca_triagem", triagem.get("confianca_triagem"))),
            "recomendacao": recomendacao,
            "texto_sugerido": sugerido,
            "justificativa": cartao.get("justificativa") or triagem.get("justificativa") or "",
            "decisao_humana": d["decisao_humana"],
            "operador": d["operador"],
            "decidido_em": d["decidido_em"] or "",
            "texto_final": _texto_final(d, cartao, alerta),
        })
    return out


def exportar(saida: str, eventos_ids: Optional[str] = None) -> int:
    rows = linhas()
    with open(saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CABECALHO, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    if eventos_ids:
        with open(eventos_ids, newline="", encoding="utf-8") as f:
            conhecidos = {r["id_evento"] for r in csv.DictReader(f)}
        faltam = [r["id_evento"] for r in rows if r["id_evento"] not in conhecidos]
        if faltam:
            print(f"AVISO: {len(faltam)} id_evento do decisoes.csv não estão em {eventos_ids}: "
                  + ", ".join(faltam[:20]) + (" …" if len(faltam) > 20 else ""), file=sys.stderr)
        else:
            print(f"ok: todos os id_evento estão em {eventos_ids}", file=sys.stderr)
    return len(rows)


def main() -> None:
    p = argparse.ArgumentParser(description="Exporta decisoes.csv do banco da triagem")
    p.add_argument("--saida", default="entregas/decisoes.csv")
    p.add_argument("--eventos-ids", default=None, help="eventos.csv para conferir os id_evento")
    a = p.parse_args()
    n = exportar(a.saida, a.eventos_ids)
    print(f"{n} decisões em {a.saida} (banco: {db.DB_PATH})")


if __name__ == "__main__":
    main()
