"""Nota do script oficial nos 5 exemplos de 21/11 com o modelo do teste cego (sem 21/11 no treino).
Modelo e perfil: só os sábados de treino de dias.csv. Ritmo ao vivo: chegadas do próprio exemplo
anteriores a feita_em − 60 s (mesma regra do treino).
Uso: python3 avalia_exemplos.py -> resultados/exemplos.csv
"""
import os, subprocess, re, tempfile
import numpy as np, pandas as pd
import eta, modelos
from prepara import dias, arquivos
from treina import carrega, rotulados, RES
from exporta import pega

D = os.path.join(eta.DATA, "exemplos")
SCORER = os.path.join(eta.DATA, "scripts", "avaliar_previsao.py")
treino = [d for d, p in dias() if p == "treino"]
rede = eta.Rede()
perfil = eta.PerfilTrechos(rede, pd.concat([eta.le_chegadas(arquivos(d)[1]) for d in treino]))
ds = carrega(treino)
m = pega("HistGB").fit(rotulados(pd.concat(ds.values())))

linhas, todas = [], []
for ex in sorted(os.listdir(D)):
    p = os.path.join(D, ex)
    gps = eta.GPS([os.path.join(p, "gps.jsonl.gz")])
    ped = pd.read_csv(os.path.join(p, "pedidos-de-previsao.csv"), dtype=str)
    ped["T"] = eta.epoch_s(ped["feita_em"])
    ch = eta.le_chegadas(os.path.join(p, "chegadas-observadas.csv"))
    f = eta.features(rede, perfil, gps, ped, eta.AoVivo(rede, perfil, ch))
    res = {}
    for nome, usa in (("v1", False), ("HistGB", True)):
        prev = f["prev_v1"].to_numpy().copy()
        if usa:
            ok = (f["ok"] == 1).to_numpy(); prev[ok] = modelos.preve(m, modelos.prepara(f[ok]))
        ordem = ped.groupby(["feita_em", "id_veiculo"]).cumcount().to_numpy() + 1
        prev = np.where(np.isnan(prev), ped["T"].to_numpy() + 78 * ordem, prev)
        out = pd.DataFrame({"feita_em": ped.feita_em, "id_veiculo": ped.id_veiculo, "stop_id": ped.stop_id,
                            "chegada_prevista": [eta.iso(x) for x in prev]})
        tmp = tempfile.NamedTemporaryFile(suffix=".csv", delete=False).name; out.to_csv(tmp, index=False)
        txt = subprocess.run(["python3", SCORER, "--previsoes", tmp, "--pedidos", os.path.join(p, "pedidos-de-previsao.csv"),
                              "--chegadas", os.path.join(p, "chegadas-observadas.csv")], capture_output=True, text=True).stdout
        res[nome] = txt
    linhas.append({"exemplo": ex, **{k: v for k, v in res.items()}})
    print(f"== {ex}\n-- v1\n{res['v1'].strip()}\n-- HistGB\n{res['HistGB'].strip()}", flush=True)

tot = []
for l in linhas:
    for nome in ("v1", "HistGB"):
        a, b = map(int, re.search(r"\((\d+) de (\d+);", l[nome]).groups())
        tot.append({"exemplo": l["exemplo"], "modelo": nome, "acertos": a, "pedidos": b, "nota": a / b})
t = pd.DataFrame(tot); t.to_csv(os.path.join(RES, "exemplos.csv"), index=False)
g = t.groupby("modelo")[["acertos", "pedidos"]].sum(); g["nota"] = g.acertos / g.pedidos
print(t.pivot(index="exemplo", columns="modelo", values="nota").round(3).to_string()); print(g.to_string())
