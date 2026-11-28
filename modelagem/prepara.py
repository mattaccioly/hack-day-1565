"""Passo 1 do pipeline: monta o dataset de cada dia listado em dias.csv.

Para cada dia: perfil de trechos aprendido SÓ com os outros dias de treino (sem vazamento),
pedidos simulados como os oficiais (próximos 15 pontos de cada veículo ativo, a cada 5 min
entre 10h20 e 11h10), features (a)–(d) e o alvo (primeira chegada observada em até 20 min).

Onde procura os arquivos de um dia AAAA-MM-DD (o primeiro que existir):
  GPS:      DATA_DIR/historico/gps-DIA.jsonl.xz | modelagem/dados/gps-DIA.jsonl.gz
  Chegadas: DATA_DIR/historico/chegadas-observadas-DIA.csv.gz | modelagem/dados/chegadas-DIA.csv
(para dias novos, calcule as chegadas com builders-day-rio/mobilidade/scripts/chegadas_observadas.py)

Uso: python3 prepara.py [--refaz]   -> cache/ds-DIA.parquet
"""
import os, sys, time
import numpy as np
import pandas as pd
import eta

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(AQUI, "dados")


def arquivos(dia):
    gps = [os.path.join(eta.DATA, "historico", f"gps-{dia}.jsonl.xz"), os.path.join(DADOS, f"gps-{dia}.jsonl.gz")]
    ch = [os.path.join(eta.DATA, "historico", f"chegadas-observadas-{dia}.csv.gz"), os.path.join(DADOS, f"chegadas-{dia}.csv")]
    g = next((p for p in gps if os.path.exists(p)), None)
    c = next((p for p in ch if os.path.exists(p)), None)
    return g, c


def dias():
    d = pd.read_csv(os.path.join(AQUI, "dias.csv"), dtype=str)
    return list(zip(d["dia"], d["papel"]))


def instantes(dia, gps=None):
    """10h20 ... 11h10 (Rio) a cada 5 min; se o arquivo do dia for curto (download parcial),
    a cada 3 min dentro da janela disponível, deixando 3 min de histórico antes do primeiro pedido."""
    base = eta.epoch_s(pd.Series([f"{dia}T13:20:00Z"]))[0]
    padrao = [base + 300 * i for i in range(11)]
    if gps is None:
        return padrao
    ts = [r[6] for regs, _ in gps.tr.values() for r in regs]
    ini, fim = min(ts), max(ts)
    if fim - ini >= 80 * 60:
        return padrao
    return list(np.arange(ini + 180, fim - 120, 180))


def main(refaz=False):
    rede = eta.Rede()
    lista = dias()
    treino = [d for d, p in lista if p == "treino"]
    ch = {}
    for d, _ in lista:
        g, c = arquivos(d)
        if not (g and c):
            print(f"{d}: arquivos não encontrados (gps={g}, chegadas={c}) — pulando"); continue
        ch[d] = eta.le_chegadas(c)
    for d, papel in lista:
        saida = os.path.join(eta.CACHE, f"ds-{d}.parquet")
        if d not in ch or (os.path.exists(saida) and not refaz):
            continue
        t = time.time()
        fontes = [x for x in treino if x != d and x in ch]
        perfil = eta.PerfilTrechos(rede, pd.concat([ch[x] for x in fontes]))
        gps = eta.GPS([arquivos(d)[0]])
        ped = eta.gera_pedidos(rede, gps, instantes(d, gps))
        f = eta.features(rede, perfil, gps, ped, eta.AoVivo(rede, perfil, ch[d]))
        f = eta.rotula(f, ch[d]).assign(dia=d, papel=papel)
        f.to_parquet(saida)
        n, k = eta.nota(f["prev_v1"].to_numpy(), f["y"].to_numpy())
        print(f"{d} ({papel}, perfil de {fontes}): {len(f)} pedidos, {k} com resposta, v1 = {n:.1%} [{time.time()-t:.0f}s]", flush=True)


if __name__ == "__main__":
    main(refaz="--refaz" in sys.argv)
