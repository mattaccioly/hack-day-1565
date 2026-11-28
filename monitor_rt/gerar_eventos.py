"""Gerador de eventos.csv pelo laço minuto a minuto em replay (Tarefa 1.3).

Roda os detectores (Nível 2) minuto a minuto sobre os arquivos de replay:
  - caso-adicional (linha 371) -> entregas/eventos-caso-adicional.csv
  - caso-principal (sábados A e B) -> entregas/eventos-caso-principal.csv
  - combinado (opcional/default) -> entregas/eventos.csv

Schema idêntico a builders-day-rio/mobilidade/referencias/modelo-eventos.csv:
  id_evento,detectado_em,tipo,servico,id_veiculo,stop_id,descricao,evidencia,confianca,modelo_detector

Uso:
    python3 -m monitor_rt.gerar_eventos
    python3 -m monitor_rt.gerar_eventos --caso adicional
    python3 -m monitor_rt.gerar_eventos --caso principal
"""
from __future__ import annotations

import argparse
import collections
import csv
import os
import time
from typing import Any

from .analisador import analisar_servico
from .coletor import iterar_janelas_replay, to_iso_utc
from .gtfs_index import DATA_DIR, REPO_ROOT, IndiceRedeRT
from .ponte_triagem import COLUNAS_EVENTOS_CSV, normalizar_evento_csv


def executar_replay_eventos(
    rede: IndiceRedeRT,
    fontes: list[str],
    data_dir: str = DATA_DIR,
    janela_min: int = 10,
    warmup_min: int = 5,
    cooldown_s: float = 600.0,
) -> list[dict[str, Any]]:
    """Executa o laço por minuto sobre uma ou mais fontes de replay e retorna eventos deduplicados."""
    eventos_saida: list[dict[str, Any]] = []
    ids_vistos: set[str] = set()

    for fonte in fontes:
        ultimo_por_chave: dict[tuple[str, str, str, str], float] = {}
        t_primeiro: float | None = None
        minutos_proc = 0

        for t_ref, snapshot, meta_base in iterar_janelas_replay(
            data_dir=data_dir,
            fonte=fonte,
            janela_min=janela_min,
        ):
            if t_primeiro is None:
                t_primeiro = t_ref
            minutos_proc += 1
            if (t_ref - t_primeiro) < warmup_min * 60.0:
                continue

            for svc, por_v in snapshot.items():
                meta = {
                    **meta_base,
                    "registros_saneados": sum(len(r) for r in por_v.values()),
                    "veiculos_unicos": len(por_v),
                }
                res = analisar_servico(
                    rede=rede,
                    servico=svc,
                    por_veiculo=por_v,
                    t_ref=t_ref,
                    meta_coleta=meta,
                    incluir_tracado=False,
                    usar_modelo=False,
                )
                for ev in res.get("eventos", []):
                    norm = normalizar_evento_csv(ev)
                    eid = norm["id_evento"]
                    if not eid or eid in ids_vistos:
                        continue
                    chave_dedup = (
                        norm["tipo"],
                        norm["servico"],
                        norm["id_veiculo"],
                        norm["stop_id"],
                    )
                    t_ant = ultimo_por_chave.get(chave_dedup)
                    if t_ant is not None and (t_ref - t_ant) < cooldown_s:
                        continue
                    ultimo_por_chave[chave_dedup] = t_ref
                    ids_vistos.add(eid)
                    eventos_saida.append(norm)

        print(
            f"[gerar_eventos] fonte={fonte}: {minutos_proc} min processados, "
            f"total acumulado={len(eventos_saida)} eventos"
        )

    eventos_saida.sort(key=lambda e: (e["detectado_em"], e["servico"], e["tipo"], e["id_evento"]))
    return eventos_saida


def salvar_eventos_csv(caminho: str, eventos: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    with open(caminho, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(COLUNAS_EVENTOS_CSV))
        writer.writeheader()
        for ev in eventos:
            writer.writerow({k: ev.get(k, "") for k in COLUNAS_EVENTOS_CSV})


def _resumo(nome: str, eventos: list[dict[str, Any]]) -> str:
    por_tipo = collections.Counter(e["tipo"] for e in eventos)
    servicos = {e["servico"] for e in eventos}
    return f"{nome}: {len(eventos)} eventos em {len(servicos)} linha(s) — {dict(por_tipo)}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera CSVs de eventos (Nível 2) no formato modelo-eventos.csv")
    parser.add_argument(
        "--caso",
        choices=("todos", "adicional", "principal"),
        default="todos",
        help="Qual caso rodar (padrão: todos)",
    )
    parser.add_argument(
        "--saida-dir",
        default=os.path.join(REPO_ROOT, "entregas"),
        help="Diretório de saída dos CSVs (padrão: entregas/)",
    )
    parser.add_argument("--janela-min", type=int, default=10)
    parser.add_argument("--warmup-min", type=int, default=5)
    parser.add_argument("--cooldown-min", type=int, default=10)
    args = parser.parse_args()

    t0 = time.time()
    rede = IndiceRedeRT(data_dir=DATA_DIR, carregar_historico=True)
    cooldown_s = max(60.0, args.cooldown_min * 60.0)

    ev_adicional: list[dict[str, Any]] = []
    ev_principal: list[dict[str, Any]] = []

    if args.caso in ("todos", "adicional"):
        ev_adicional = executar_replay_eventos(
            rede=rede,
            fontes=["caso-adicional"],
            janela_min=args.janela_min,
            warmup_min=args.warmup_min,
            cooldown_s=cooldown_s,
        )
        p_adic = os.path.join(args.saida_dir, "eventos-caso-adicional.csv")
        salvar_eventos_csv(p_adic, ev_adicional)
        print(_resumo(p_adic, ev_adicional))

    if args.caso in ("todos", "principal"):
        ev_principal = executar_replay_eventos(
            rede=rede,
            fontes=["caso-principal-a", "caso-principal-b"],
            janela_min=args.janela_min,
            warmup_min=args.warmup_min,
            cooldown_s=cooldown_s,
        )
        p_princ = os.path.join(args.saida_dir, "eventos-caso-principal.csv")
        salvar_eventos_csv(p_princ, ev_principal)
        print(_resumo(p_princ, ev_principal))

    if args.caso == "todos":
        combinados = ev_adicional + ev_principal
        vistos: set[str] = set()
        unicos = []
        for e in combinados:
            if e["id_evento"] not in vistos:
                vistos.add(e["id_evento"])
                unicos.append(e)
        unicos.sort(key=lambda e: (e["detectado_em"], e["servico"], e["tipo"], e["id_evento"]))
        p_all = os.path.join(args.saida_dir, "eventos.csv")
        salvar_eventos_csv(p_all, unicos)
        print(_resumo(p_all, unicos))

    print(f"[gerar_eventos] concluído em {time.time() - t0:.1f}s ({to_iso_utc(time.time())})")


if __name__ == "__main__":
    main()
