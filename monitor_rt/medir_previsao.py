"""Compara, nos mesmos pedidos dos 5 exemplos (21/11), a previsão v1 (modelagem/eta.py) com a
do monitor_rt, com e sem o ajuste de ritmo de 0,35. Os dois aprendem só com 07 e 14/11 (sem vazar o dia do teste).

Resultado em 28/11 (4.193 pedidos, dentro de 2 min): v1 77,1% | monitor_rt com ajuste 75,0% | sem ajuste 78,0%."""
import os, sys, tempfile, time
import numpy as np, pandas as pd

# Uso (na raiz do repositório): python3 -m monitor_rt.medir_previsao
WT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.abspath(os.environ.get("DATA_DIR", os.path.join(WT, "builders-day-rio", "mobilidade")))
os.environ["DATA_DIR"] = DATA
sys.path.insert(0, os.path.join(WT, "modelagem")); sys.path.insert(0, WT)
import eta
from monitor_rt import gtfs_index
from monitor_rt.analisador import _analisar_veiculo_no_gtfs
from monitor_rt.coletor import coletar_replay, to_iso_utc

# monitor_rt com perfil só de 07 e 14/11 (sem vazar o dia dos exemplos)
tmp = tempfile.mkdtemp(prefix="dados_sem_2111_")
os.symlink(os.path.join(DATA, "referencias"), os.path.join(tmp, "referencias"))
os.makedirs(os.path.join(tmp, "historico"))
for d in ("07", "14"):
    n = f"chegadas-observadas-2026-11-{d}.csv.gz"
    os.symlink(os.path.join(DATA, "historico", n), os.path.join(tmp, "historico", n))
gtfs_index.CACHE_DIR = tempfile.mkdtemp(prefix="cache_sem_2111_")
t = time.time()
rede_rt = gtfs_index.IndiceRedeRT(data_dir=tmp)
print(f"monitor_rt: {len(rede_rt.med_trecho)} trechos ({time.time()-t:.0f}s)", flush=True)

rede = eta.Rede()
treino = pd.concat([eta.le_chegadas(f"{DATA}/historico/chegadas-observadas-2026-11-{d}.csv.gz") for d in ("07", "14")])
perfil = eta.PerfilTrechos(rede, treino)
print(f"v1: {len(perfil.med)} trechos ({time.time()-t:.0f}s)", flush=True)

def prev_rt(linha, ped):
    """Devolve (com ajuste de ritmo, sem ajuste) em segundos desde 1970, na ordem dos pedidos."""
    com, sem = np.full(len(ped), np.nan), np.full(len(ped), np.nan)
    for T, g in ped.groupby("T"):
        t_ref, por_v, _ = coletar_replay(data_dir=DATA, fonte=f"linha-{linha}", hora_simulada=to_iso_utc(T), janela_min=10)
        estado = {}
        for i, vid, sid, svc in zip(g.index, g["id_veiculo"], g["stop_id"], g["servico"]):
            regs = por_v.get(vid)
            if not regs:
                continue
            if vid not in estado:
                estado[vid] = _analisar_veiculo_no_gtfs(rede_rt, vid, regs, t_ref, servico_hint=svc)
            b = estado[vid]
            s, d0 = b.get("shape_id"), b.get("distancia_no_tracado_m")
            if not s or d0 is None:
                continue
            alvo = next((p for p in rede_rt.pts_por_shape.get(s, []) if p[1] == sid and p[3] > d0 + 25.0), None)
            if not alvo:
                continue
            t_hist, _ = rede_rt.tempo_tipico(s, b["servico"], d0, alvo[3])
            mult = 1.0 + 0.35 * ((b.get("fator_ritmo_veiculo") or 1.0) - 1.0)
            t0 = regs[-1]["t"]
            com[ped.index.get_loc(i)] = t_ref + max(15.0, t0 + t_hist * mult - t_ref)
            sem[ped.index.get_loc(i)] = t_ref + max(15.0, t0 + t_hist - t_ref)
    return com, sem

def faixas(nome, prev, y, h):
    m = ~np.isnan(y)
    ok = np.nan_to_num(np.abs(prev - y), nan=1e9) <= 120
    partes = [f"{ok[m & (h >= a) & (h < b)].mean():.1%}" for a, b in ((0, 300), (300, 600), (600, 1201))]
    resp = (~np.isnan(prev[m])).mean()
    mae = np.nanmean(np.abs(prev - y)[m]) / 60
    print(f"  {nome:<34} {ok[m].mean():6.1%} | 0-5: {partes[0]:>6}  5-10: {partes[1]:>6}  10-20: {partes[2]:>6} | respondeu {resp:.1%} | erro médio {mae:.2f} min")

tot = []
for linha in ("629", "557", "483", "867", "863"):
    ex = f"{DATA}/exemplos/linha-{linha}"
    ped = pd.read_csv(f"{ex}/pedidos-de-previsao.csv", dtype=str).reset_index(drop=True)
    ped["T"] = eta.epoch_s(ped["feita_em"])
    f = eta.features(rede, perfil, eta.GPS([f"{ex}/gps.jsonl.gz"]), ped)
    f = eta.rotula(f, eta.le_chegadas(f"{ex}/chegadas-observadas.csv"))
    f["rt_com"], f["rt_sem"] = prev_rt(linha, ped)
    f["linha"] = linha
    tot.append(f)
    y = f["y"].to_numpy(); h = y - f["T"].to_numpy()
    print(f"linha {linha} (n={int((~np.isnan(y)).sum())}, {time.time()-t:.0f}s)", flush=True)
    faixas("v1 (modelagem/eta.py)", f["prev_v1"].to_numpy(), y, h)
    faixas("monitor_rt com ajuste de ritmo", f["rt_com"].to_numpy(), y, h)
    faixas("monitor_rt sem ajuste", f["rt_sem"].to_numpy(), y, h)

f = pd.concat(tot); y = f["y"].to_numpy(); h = y - f["T"].to_numpy()
print(f"TOTAL (n={int((~np.isnan(y)).sum())})")
faixas("v1 (modelagem/eta.py)", f["prev_v1"].to_numpy(), y, h)
faixas("monitor_rt com ajuste de ritmo", f["rt_com"].to_numpy(), y, h)
faixas("monitor_rt sem ajuste", f["rt_sem"].to_numpy(), y, h)
# mesmos pedidos respondidos pelos dois
m = ~np.isnan(y) & ~np.isnan(f["prev_v1"].to_numpy()) & ~np.isnan(f["rt_com"].to_numpy())
print(f"Só pedidos que os dois respondem (n={int(m.sum())}):")
for nome, c in (("v1", "prev_v1"), ("monitor_rt com ajuste", "rt_com"), ("monitor_rt sem ajuste", "rt_sem")):
    print(f"  {nome:<26} {(np.abs(f[c].to_numpy() - y)[m] <= 120).mean():.1%}")
