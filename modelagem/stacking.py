"""Stacking dos modelos complementares (como em Peres et al., 2022: base learners + meta learner).

Base learners: HistGB (melhor no horizonte longo), Random Forest (erro diferente do boosting),
v1 perfil e Kalman (melhores até 5 min).
Meta learners testados: regressão linear, regressão linear por faixa de horizonte e HistGB raso.

Sem vazamento:
- previsões fora da amostra (OOF): cada sábado de treino previsto por bases treinadas nos outros;
- o meta learner é escolhido por validação cruzada nessas OOF (ajusta em um dia, mede no outro);
- teste cego 21/11: base learners treinados nos sábados de treino, meta em todas as OOF, medido uma vez.
Uso: python3 stacking.py   -> resultados/stacking.csv
"""
import os
import numpy as np, pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import HistGradientBoostingRegressor
import modelos
from treina import carrega, rotulados, RES
from exporta import pega

BASES = ["HistGB", "Random Forest", "v1 perfil por trecho", "Kalman (ritmo)"]
FAIXAS = [0, 300, 600, 1e9]           # horizonte previsto pelo v1 (s): até 5, 5–10, >10 min


def matriz(prev_viagem, f):
    """Entradas do meta: viagem prevista por cada base + horizonte (v1) e pontos à frente."""
    X = pd.DataFrame({b: prev_viagem[b] for b in BASES})
    X["horizonte_v1"] = prev_viagem["v1 perfil por trecho"] - (f["T"].to_numpy() - f["t0"].to_numpy())
    X["n_pontos"] = f["n_pontos"].to_numpy()
    return X


class MetaLinear:
    nome = "linear"
    def fit(self, X, y): self.m = LinearRegression().fit(X[BASES], y); return self
    def predict(self, X): return self.m.predict(X[BASES])


class MetaLinearFaixa:
    nome = "linear por horizonte"
    def fit(self, X, y):
        self.ms = {}
        for i in range(len(FAIXAS) - 1):
            s = (X["horizonte_v1"] > FAIXAS[i]) & (X["horizonte_v1"] <= FAIXAS[i + 1])
            self.ms[i] = LinearRegression().fit(X.loc[s, BASES], y[s.to_numpy()])
        return self
    def predict(self, X):
        out = np.zeros(len(X))
        for i, m in self.ms.items():
            s = ((X["horizonte_v1"] > FAIXAS[i]) & (X["horizonte_v1"] <= FAIXAS[i + 1])).to_numpy()
            if s.any(): out[s] = m.predict(X.loc[s, BASES])
        return out


class MetaHGB:
    nome = "HistGB raso"
    def fit(self, X, y):
        self.m = HistGradientBoostingRegressor(loss="absolute_error", max_depth=3, max_iter=200, learning_rate=0.05, random_state=0).fit(X, y); return self
    def predict(self, X): return self.m.predict(X)


def viagens(treino_df, alvo_df):
    out = {}
    for b in BASES:
        m = pega(b).fit(treino_df); out[b] = m.viagem(alvo_df)
    return out


def acerto(prev_viagem, f):
    p = np.maximum(f["T"].to_numpy(), f["t0"].to_numpy() + prev_viagem)
    return modelos.metricas(p, f)


if __name__ == "__main__":
    from prepara import dias
    treino = [d for d, p in dias() if p == "treino"]; teste = [d for d, p in dias() if p == "teste_cego"][0]
    ds = {d: rotulados(v).reset_index(drop=True) for d, v in carrega(treino + [teste]).items()}
    te = ds[teste]
    # OOF: cada sábado de treino previsto por bases treinadas nos outros sábados de treino
    X, Y = {}, {}
    for d in treino:
        X[d] = matriz(viagens(pd.concat([ds[x] for x in treino if x != d]), ds[d]), ds[d]); Y[d] = (ds[d]["y"] - ds[d]["t0"]).to_numpy()
        print(d, "OOF pronto", flush=True)
    linhas = []
    for Meta in (MetaLinear, MetaLinearFaixa, MetaHGB):
        r = [acerto(Meta().fit(pd.concat([X[x] for x in treino if x != d]), np.concatenate([Y[x] for x in treino if x != d])).predict(X[d]), ds[d])["pct_2min"] for d in treino]
        linhas.append({"meta": Meta.nome, "validacao_cruzada_pct_2min": np.mean(r)})
        print(f"meta {Meta.nome:22s} | validação cruzada nas OOF: {np.mean(r):.1%}")
    hgb_cv = np.mean([acerto(X[d]["HistGB"].to_numpy(), ds[d])["pct_2min"] for d in treino])
    print(f"referência: HistGB sozinho nas mesmas OOF: {hgb_cv:.1%}")
    melhor = max(linhas, key=lambda x: x["validacao_cruzada_pct_2min"])["meta"]
    # teste cego (uma vez): bases em 07+14, meta em todas as OOF
    tr = pd.concat([ds[x] for x in treino]); Xt = matriz(viagens(tr, te), te)
    Meta = {c.nome: c for c in (MetaLinear, MetaLinearFaixa, MetaHGB)}[melhor]
    meta = Meta().fit(pd.concat([X[x] for x in treino]), np.concatenate([Y[x] for x in treino]))
    rs = acerto(meta.predict(Xt), te); rh = acerto(Xt["HistGB"].to_numpy(), te)
    print(f"\nescolhido na validação: meta {melhor}")
    for nome, r in [("Stacking", rs), ("HistGB sozinho", rh)]:
        print(f"TESTE CEGO 21/11 | {nome:15s} | ≤2 min {r['pct_2min']:.1%} | MAE {r['mae_min']:.2f} | 0-5 {r['pct_0_5']:.1%} 5-10 {r['pct_5_10']:.1%} 10-20 {r['pct_10_20']:.1%}")
    if melhor != "HistGB raso" and hasattr(meta, "m"):
        print("pesos:", dict(zip(BASES, np.round(meta.m.coef_, 3))), "intercepto", round(float(meta.m.intercept_), 1))
    ok_s = np.abs(np.maximum(te["T"], te["t0"] + meta.predict(Xt)) - te["y"]) <= 120
    ok_h = np.abs(np.maximum(te["T"], te["t0"] + Xt["HistGB"]) - te["y"]) <= 120
    from scipy.stats import binomtest
    n10 = int((ok_s & ~ok_h).sum()); n01 = int((~ok_s & ok_h).sum())
    d = (ok_s.astype(float) - ok_h.astype(float)).to_numpy(); rng = np.random.default_rng(0)
    bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(500)]
    print(f"stacking − HistGB: {100*d.mean():+.2f} p.p. [IC95 {100*np.percentile(bs,2.5):+.2f}; {100*np.percentile(bs,97.5):+.2f}] | McNemar p = {binomtest(n10, n10+n01).pvalue:.3g}")
    pd.DataFrame(linhas + [{"meta": f"TESTE {melhor}", "validacao_cruzada_pct_2min": rs["pct_2min"]}]).to_csv(os.path.join(RES, "stacking.csv"), index=False)
