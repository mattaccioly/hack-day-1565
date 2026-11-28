"""Exporta acoes.csv: as decisões do operador nos casos críticos (tarefa 2.5).

Uso:
    python3 -m triagem.exportar_acoes --saida triagem/acoes.csv

Registro nosso, fora da entrega oficial (que é o decisoes.csv). Uma linha por decisão.
O sistema registra a decisão; não despacha nada.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys

from . import db

CABECALHO = [
    "id_cartao", "id_evento", "servico", "tipo", "sinal", "situacao", "envio_proposto",
    "local_stop_id", "local_nome", "local_lat", "local_lon", "alerta_publico", "origem",
    "n_casos_parecidos", "decisao", "operador", "decidido_em", "texto_final", "id_alerta", "simulado",
]


def linhas() -> list[dict]:
    out = []
    for a in db.listar_acoes():
        local = a.get("local") or {}
        if isinstance(local, str):
            try:
                local = json.loads(local)
            except ValueError:
                local = {"trecho": local}
        out.append({
            "id_cartao": a.get("id_cartao"), "id_evento": a.get("id_evento"), "servico": a.get("servico"),
            "tipo": a.get("tipo"), "sinal": a.get("sinal"), "situacao": a.get("situacao"),
            "envio_proposto": a.get("envio_proposto"), "local_stop_id": local.get("stop_id"),
            "local_nome": local.get("stop_name") or local.get("trecho"), "local_lat": local.get("lat"),
            "local_lon": local.get("lon"), "alerta_publico": a.get("alerta_publico"), "origem": a.get("origem"),
            "n_casos_parecidos": a.get("n_casos_parecidos"), "decisao": a.get("acao"),
            "operador": a.get("operador"), "decidido_em": a.get("decidido_em"),
            "texto_final": a.get("texto_final") or "", "id_alerta": a.get("id_alerta") or "",
            "simulado": "true" if a.get("simulado") else "false",
        })
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--saida", default="triagem/acoes.csv")
    args = ap.parse_args(argv)
    rows = linhas()
    with open(args.saida, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CABECALHO)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("" if r.get(k) is None else r[k]) for k in CABECALHO})
    print(f"{len(rows)} ações em {args.saida}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
