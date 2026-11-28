"""Passo 4 do pipeline: treina o modelo escolhido na validação com TODOS os dias rotulados
(treino + teste cego, depois de o teste já ter sido medido) e salva os artefatos versionados.

Também calcula a faixa de incerteza (P10/P90 do erro) por horizonte, medida de forma honesta:
modelo treinado só nos dias de treino, erro medido no teste cego.

Uso: python3 exporta.py [NOME_DO_MODELO]   (padrão: HistGB)
Saída: artefatos/atual/{modelo.pkl, perfil.pkl, faixas.json, metricas.json}
"""
import json, os, pickle, sys, time
import numpy as np, pandas as pd
import eta, modelos
from prepara import dias, arquivos
from treina import carrega, rotulados

AQUI = os.path.dirname(os.path.abspath(__file__))
ESCOLHIDO = sys.argv[1] if len(sys.argv) > 1 else "HistGB"
FAIXAS_H = [(0, 2), (2, 5), (5, 10), (10, 20)]


def pega(nome):
    return next(m for m in modelos.candidatos() if m.nome == nome)


if __name__ == "__main__":
    lista = dias()
    treino = [d for d, p in lista if p == "treino"]; teste = [d for d, p in lista if p == "teste_cego"]
    ds = carrega(treino + teste)

    # faixa honesta: treino -> teste
    m = pega(ESCOLHIDO).fit(rotulados(pd.concat([ds[d] for d in treino])))
    te = rotulados(pd.concat([ds[d] for d in teste]))
    prev = modelos.preve(m, te)
    erro = (te["y"].to_numpy() - prev) / 60                      # >0: chegou depois do previsto
    hprev = (prev - te["T"].to_numpy()) / 60
    faixas = []
    for a, b in FAIXAS_H:
        s = (hprev > a) & (hprev <= b) if a else (hprev <= b)
        p10, p90 = np.percentile(erro[s], [10, 90])
        faixas.append({"horizonte_min": [a, b], "p10_min": round(float(p10), 2), "p90_min": round(float(p90), 2),
                       "pct_2min": round(float(np.mean(np.abs(erro[s]) <= 2)), 4), "n": int(s.sum())})
    met = modelos.metricas(prev, te)

    # modelo final com todos os dias rotulados
    t = time.time()
    final = pega(ESCOLHIDO).fit(rotulados(pd.concat([ds[d] for d in treino + teste])))
    rede = eta.Rede()
    todos = pd.concat([eta.le_chegadas(arquivos(d)[1]) for d in treino + teste])
    perfil = eta.PerfilTrechos(rede, todos)
    perfil_leve = {"med": perfil.med, "vel_servico": perfil.vel_servico, "vel_global": perfil.vel_global}

    versao = time.strftime("%Y%m%d-%H%M")
    out = os.path.join(AQUI, "artefatos", "atual"); os.makedirs(out, exist_ok=True)
    pickle.dump(final, open(os.path.join(out, "modelo.pkl"), "wb"))
    pickle.dump(perfil_leve, open(os.path.join(out, "perfil.pkl"), "wb"))
    json.dump({"versao": versao, "modelo": ESCOLHIDO, "features": modelos.FEATS, "faixas": faixas},
              open(os.path.join(out, "faixas.json"), "w"), ensure_ascii=False, indent=1)
    json.dump({"versao": versao, "modelo": ESCOLHIDO, "treinado_com": treino + teste,
               "teste_cego": {"dias": teste, "treinado_com": treino, **met}},
              open(os.path.join(out, "metricas.json"), "w"), ensure_ascii=False, indent=1)
    print(f"{ESCOLHIDO} v{versao}: teste {met['pct_2min']:.1%} | faixas {faixas} [{time.time()-t:.0f}s]")
