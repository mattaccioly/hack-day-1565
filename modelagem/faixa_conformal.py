"""Faixa conformal por horizonte (80% e 95%): medição honesta de cobertura e largura.
1) Previsões fora da amostra: cada sábado de treino é previsto por um HistGB treinado nos outros
   sábados de treino; 21/11 pelo HistGB treinado nos 3 sábados de treino.
2) Rodízio: percentis do erro calibrados em 3 sábados, cobertura e largura medidas no 4º.
Uso: python3 faixa_conformal.py -> resultados/faixa_conformal.csv (não altera artefatos)
"""
import os
import numpy as np, pandas as pd
import modelos
from treina import carrega, rotulados, RES
from exporta import pega
from prepara import dias

BANDAS = [(0, 2), (2, 5), (5, 10), (10, 20)]
NIVEIS = {"80%": (10, 90), "95%": (2.5, 97.5)}
treino = [d for d, p in dias() if p == "treino"]; teste = [d for d, p in dias() if p == "teste_cego"]
ds = {d: rotulados(v).reset_index(drop=True) for d, v in carrega(treino + teste).items()}

oof = {}
for d in ds:
    base = [x for x in treino if x != d]
    m = pega("HistGB").fit(pd.concat([ds[x] for x in base]))
    f = ds[d]; p = modelos.preve(m, f)
    oof[d] = pd.DataFrame({"e": f.y.to_numpy() - p, "h": (p - f["T"].to_numpy()) / 60,
                           "sem_ritmo": f.live_ratio.isna().to_numpy(), "parado": (f.parado > 60).to_numpy()})
    print(d, "previsto fora da amostra", flush=True)


def banda(h):
    return np.select([h <= 2, h <= 5, h <= 10], [0, 1, 2], 3)


linhas = []
for alvo in ds:
    cal = pd.concat([oof[x] for x in ds if x != alvo]); ev = oof[alvo]
    bc, be = banda(cal.h.to_numpy()), banda(ev.h.to_numpy())
    for nivel, (a, b) in NIVEIS.items():
        lo = np.zeros(len(ev)); hi = np.zeros(len(ev))
        for k in range(4):
            n = (bc == k).sum()
            # quantis conformais (correção de amostra finita)
            qa = max(0.0, np.floor((n + 1) * a / 100) / n); qb = min(1.0, np.ceil((n + 1) * b / 100) / n)
            plo, phi = np.quantile(cal.e.to_numpy()[bc == k], [qa, qb])
            lo[be == k], hi[be == k] = plo, phi
        cob = (ev.e.to_numpy() >= lo) & (ev.e.to_numpy() <= hi); larg = (hi - lo) / 60
        r = {"nivel": nivel, "avaliado_em": alvo, "cobertura": cob.mean(), "largura_min": larg.mean(),
             "cob_sem_ritmo": cob[ev.sem_ritmo].mean(), "cob_parado_60s": cob[ev.parado].mean()}
        for k, (x, y) in enumerate(BANDAS):
            r[f"cob_{x}_{y}"] = cob[be == k].mean(); r[f"larg_{x}_{y}"] = larg[be == k].mean()
        linhas.append(r)
res = pd.DataFrame(linhas)
res.to_csv(os.path.join(RES, "faixa_conformal.csv"), index=False)
print(res.groupby("nivel").mean(numeric_only=True).T.to_string(float_format=lambda v: f"{v:.3f}"))
print(res[["nivel", "avaliado_em", "cobertura", "largura_min"]].to_string(index=False))


# Interval score (Gneiting & Raftery, 2007), em minutos, medido no rodízio
def interval_score(e, lo, hi, alfa):
    return ((hi - lo) + (2 / alfa) * (lo - e) * (e < lo) + (2 / alfa) * (e - hi) * (e > hi)) / 60


IS = {n: [] for n in NIVEIS}
for alvo in ds:
    cal = pd.concat([oof[x] for x in ds if x != alvo]); ev = oof[alvo]
    bc, be = banda(cal.h.to_numpy()), banda(ev.h.to_numpy())
    for nivel, (a, b) in NIVEIS.items():
        lo = np.zeros(len(ev)); hi = np.zeros(len(ev))
        for k in range(4):
            lo[be == k], hi[be == k] = np.quantile(cal.e.to_numpy()[bc == k], [a / 100, b / 100])
        IS[nivel].append(interval_score(ev.e.to_numpy(), lo, hi, 1 - (b - a) / 100).mean())
print("interval score médio (min):", {n: round(float(np.mean(v)), 2) for n, v in IS.items()})
res.assign(interval_score_min=[IS[r.nivel][list(ds).index(r.avaliado_em)] for r in res.itertuples()]).to_csv(
    os.path.join(RES, "faixa_conformal.csv"), index=False)

# Faixa de produção: conformal calibrado nos 4 sábados (fora da amostra), 80% para o app e 95% para referência
import json
tudo = pd.concat(oof.values()); bt = banda(tudo.h.to_numpy())
arq = os.path.join(os.path.dirname(os.path.abspath(__file__)), "artefatos", "atual", "faixas.json")
meta = json.load(open(arq, encoding="utf-8"))
fx = []
for k, (x, y) in enumerate(BANDAS):
    e = tudo.e.to_numpy()[bt == k]; n = len(e)
    q = {p: float(np.quantile(e, min(1, max(0, (np.ceil if p > 50 else np.floor)((n + 1) * p / 100) / n)))) / 60 for p in (2.5, 10, 90, 97.5)}
    fx.append({"horizonte_min": [x, y], "p10_min": round(q[10], 2), "p90_min": round(q[90], 2),
               "p025_min": round(q[2.5], 2), "p975_min": round(q[97.5], 2), "n": int(n)})
meta["faixas"] = fx
meta["metodo_faixa"] = "conformal por horizonte (Vovk; Angelopoulos & Bates 2021): erros fora da amostra dos 4 sábados; p10/p90 = 80% (app), p025/p975 = 95%"
json.dump(meta, open(arq, "w"), ensure_ascii=False, indent=1)
print(json.dumps(fx, ensure_ascii=False))
