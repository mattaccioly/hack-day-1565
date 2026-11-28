"""Pipeline completo de treino da previsão de chegada, em um comando.

    cd modelagem && DATA_DIR=<...>/builders-day-rio/mobilidade python3 pipeline.py [--refaz] [--modelo HistGB] [--sem-entrega]

1. prepara.py   datasets por dia (dias.csv), sem vazamento
2. treina.py    validação cruzada deixando um sábado de treino de fora; escolhe pelo % dentro de 2 min
3. avalia.py    teste cego (uma vez, depois da escolha)
4. exporta.py   artefatos/atual (modelo.pkl, perfil.pkl, faixas.json, metricas.json)
5. gera_entrega.py v2   entregas/previsoes-caso-*.csv

Para atualizar com mais dados: python3 adiciona_dia.py gps-AAAA-MM-DD.jsonl.gz  e rode este script de novo.
"""
import os, subprocess, sys
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))


def roda(*args):
    print(f"\n=== {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, *args], cwd=AQUI, check=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    roda("prepara.py", *(["--refaz"] if "--refaz" in a else []))
    roda("treina.py")
    val = pd.read_csv(os.path.join(AQUI, "resultados", "validacao.csv"))
    melhor = val.groupby("modelo")["pct_2min"].mean().idxmax()
    escolhido = a[a.index("--modelo") + 1] if "--modelo" in a else melhor
    print(f"\nEscolhido na validação: {melhor}" + (f" | usando {escolhido} (forçado)" if escolhido != melhor else ""))
    roda("avalia.py")
    roda("exporta.py", escolhido)
    if "--sem-entrega" not in a:
        roda("gera_entrega.py", "v2")
