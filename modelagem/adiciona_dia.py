"""Adiciona um sábado novo ao pipeline (dados baixados da API com baixa_sabados.py / Colab).

Uso: python3 adiciona_dia.py caminho/gps-AAAA-MM-DD.jsonl.gz [treino|validacao|teste_cego]

1. copia o GPS para modelagem/dados/ (fora do git);
2. calcula as chegadas observadas com o script oficial dos organizadores (chegadas_observadas.py);
3. acrescenta a linha em dias.csv (papel padrão: treino).
Depois rode: python3 -m modelagem.pipeline   (ou python3 pipeline.py dentro de modelagem/)
"""
import os, re, shutil, subprocess, sys
import pandas as pd
import eta

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(AQUI, "dados")


def main(origem, papel="treino"):
    dia = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(origem)).group(1)
    if dia == "2026-11-21" and papel == "treino":
        sys.exit("21/11 é o teste cego: não entra no treino.")
    os.makedirs(DADOS, exist_ok=True)
    gps = os.path.join(DADOS, f"gps-{dia}.jsonl.gz")
    if os.path.abspath(origem) != gps:
        shutil.copy(origem, gps)
    ch = os.path.join(DADOS, f"chegadas-{dia}.csv")
    script = os.path.join(eta.DATA, "scripts", "chegadas_observadas.py")
    gtfs = os.path.join(eta.DATA, "referencias", "gtfs_schedule.zip")
    print(subprocess.run([sys.executable, script, gtfs, gps, ch], capture_output=True, text=True, check=True).stdout.strip())
    arq = os.path.join(AQUI, "dias.csv")
    d = pd.read_csv(arq, dtype=str)
    d = d[d["dia"] != dia]
    d = pd.concat([d, pd.DataFrame([{"dia": dia, "papel": papel}])]).sort_values("dia")
    d.to_csv(arq, index=False)
    print(f"{dia} adicionado como {papel}. dias.csv:\n{d.to_string(index=False)}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "treino")
