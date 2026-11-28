"""Gera os CSVs de entrega (caso adicional e caso principal).

Uso: python3 gera_entrega.py [v1|v2]
Saída: entregas/previsoes-caso-adicional.csv e entregas/previsoes-caso-principal.csv
Pedido sem estado no traçado recebe uma previsão de reserva (nunca fica em branco).
"""
import os, sys, time
import numpy as np, pandas as pd
import eta

VERSAO = sys.argv[1] if len(sys.argv) > 1 else "v1"
D = eta.DATA
OUT = os.path.join(os.path.dirname(__file__), "..", "entregas")
os.makedirs(OUT, exist_ok=True)

rede = eta.Rede()
hist = pd.concat([eta.le_chegadas(f"{D}/historico/chegadas-observadas-2026-11-{d}.csv.gz") for d in ("07", "14", "21")])
perfil = eta.PerfilTrechos(rede, hist)

modelo = None
if VERSAO == "v2":
    import pickle, modelos
    modelo = pickle.load(open(os.path.join(os.path.dirname(__file__), "artefatos", "atual", "modelo.pkl"), "rb"))
# chegadas observadas dos próprios arquivos de GPS dos casos (calculadas com o script dos organizadores;
# todas anteriores a feita_em) -> features ao vivo (ritmo dos outros ônibus e do próprio ônibus)
CH_CASO = {"caso-adicional": ["caso-adicional_gps.csv"],
           "caso-principal": ["caso-principal_gps-sabado-a.csv", "caso-principal_gps-sabado-b.csv"]}

casos = {"caso-adicional": ["gps.jsonl.gz"], "caso-principal": ["gps-sabado-a.jsonl.xz", "gps-sabado-b.jsonl.xz"]}
for caso, arqs in casos.items():
    t = time.time()
    gps = eta.GPS([f"{D}/{caso}/{a}" for a in arqs])
    ped = pd.read_csv(f"{D}/{caso}/pedidos-de-previsao.csv", dtype=str)
    ped["T"] = eta.epoch_s(ped["feita_em"])
    aov = None
    if modelo is not None:
        chc = pd.concat([eta.le_chegadas(os.path.join(eta.CACHE, "chegadas", a)) for a in CH_CASO[caso]])
        aov = eta.AoVivo(rede, perfil, chc)
    f = eta.features(rede, perfil, gps, ped, aov)
    prev = f["prev_v1"].to_numpy()
    if modelo is not None:
        ok = (f["ok"] == 1).to_numpy()
        fm = modelos.prepara(f[ok])
        prev = prev.copy(); prev[ok] = modelos.preve(modelo, fm)
    # reserva: 1,3 min por ponto à frente na lista do veículo (regra de bolso dos organizadores)
    ordem = ped.groupby(["feita_em", "id_veiculo"]).cumcount().to_numpy() + 1
    reserva = ped["T"].to_numpy() + 78 * ordem
    sem = np.isnan(prev)
    prev = np.where(sem, reserva, prev)
    out = pd.DataFrame({"feita_em": ped["feita_em"], "id_veiculo": ped["id_veiculo"], "stop_id": ped["stop_id"],
                        "chegada_prevista": [eta.iso(x) for x in prev]})
    caminho = os.path.join(OUT, f"previsoes-{caso}.csv")
    out.to_csv(caminho, index=False)
    print(f"{caso}: {len(out)} previsões ({sem.mean():.1%} pela reserva) -> {caminho} [{time.time()-t:.0f}s]")
