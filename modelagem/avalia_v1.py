"""Mede o modelo v1 (perfil de tempos por trecho) nos 5 exemplos de 21/11, aprendendo só com 07/11 e 14/11."""
import os, time
import numpy as np, pandas as pd
import eta

D = eta.DATA
t = time.time()
rede = eta.Rede()
treino = pd.concat([eta.le_chegadas(f"{D}/historico/chegadas-observadas-2026-11-{d}.csv.gz") for d in ("07", "14")])
perfil = eta.PerfilTrechos(rede, treino)
print(f"perfil: {len(perfil.med)} trechos com mediana ({time.time()-t:.0f}s)")

tot = []
for linha in ("629", "557", "483", "867", "863"):
    ex = f"{D}/exemplos/linha-{linha}"
    gps = eta.GPS([f"{ex}/gps.jsonl.gz"])
    ped = pd.read_csv(f"{ex}/pedidos-de-previsao.csv", dtype=str)
    ped["T"] = eta.epoch_s(ped["feita_em"])
    f = eta.features(rede, perfil, gps, ped)
    f = eta.rotula(f, eta.le_chegadas(f"{ex}/chegadas-observadas.csv"))
    n, k = eta.nota(f["prev_v1"].to_numpy(), f["y"].to_numpy())
    cob = f["ok"].mean()
    print(f"linha {linha}: v1 dentro de 2 min = {n:.1%} (n={k}) | pedidos com estado no traçado: {cob:.1%}")
    tot.append(f.assign(linha=linha))
f = pd.concat(tot)
n, k = eta.nota(f["prev_v1"].to_numpy(), f["y"].to_numpy())
print(f"TOTAL v1: {n:.1%} em {k} pedidos com resposta ({time.time()-t:.0f}s)")
f.to_parquet(os.path.join(eta.CACHE, "exemplos_v1.parquet"))
