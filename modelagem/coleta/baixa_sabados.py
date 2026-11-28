#!/usr/bin/env python3
"""Baixa vários sábados de GPS dos ônibus (API aberta da SMTR) no formato oficial do desafio.

Rode no terminal do VS Code (Windows, Mac ou Linux), dentro da pasta "Builders Day":
    python baixa_sabados.py

Só usa a biblioteca padrão do Python 3.9+. Salva em ./historico_api/gps-AAAA-MM-DD.jsonl.gz
(uma linha por minuto: {"minuto_utc": ..., "registros": [...]}), igual a builders-day-rio/mobilidade.

- Janela: 10h00 às 11h30 (hora do Rio) = 13:00 a 14:30 UTC, 90 minutos por sábado.
- Paralelo (vários minutos ao mesmo tempo), mas abaixo do limite de 5 requisições/s da API.
- Pode interromper (Ctrl+C) e rodar de novo: retoma de onde parou (cache por minuto em ./historico_api/_minutos/).
- A API guarda ~3 meses (testado: 05/09/2026 tem dados; 01/08/2026 não).

Para escolher outros sábados:  python baixa_sabados.py 2026-10-31 2026-10-24
"""
import datetime as dt, gzip, json, os, sys, threading, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

URL = "https://its.mobilidade.rio/v1/geolocalizacao/veiculos"
CAMPOS = ["id_veiculo", "modo", "servico", "sentido", "latitude", "longitude", "velocidade",
          "route_id", "trip_id", "shape_id", "direction_id", "datetime"]
# 28/11 = teste (hoje). Os demais = treino. 21/11 NÃO entra (é o teste cego); 07 e 14/11 já temos.
SABADOS = ["2026-10-31", "2026-10-24", "2026-10-17"]   # 3 sábados de treino. Hoje (28/11) a API está dando erro 500 depois das 10h12: tente "2026-11-28" mais tarde.
# JANELA (hora do Rio). Ex.: "10:00" a "10:40" baixa 40 minutos (já rende chegadas para o perfil por trecho).
HORA_INICIO_RIO, HORA_FIM_RIO = "10:00", "11:30"
def _min(h): hh, mm = map(int, h.split(":")); return hh * 60 + mm
INICIO_UTC = f"{(_min(HORA_INICIO_RIO) + 180) // 60:02d}:{(_min(HORA_INICIO_RIO) + 180) % 60:02d}"   # Rio = UTC-3
MINUTOS = _min(HORA_FIM_RIO) - _min(HORA_INICIO_RIO)
MAX_REQ_S, WORKERS = 2.0, 6    # gentil com a API pública
SAIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "historico_api")
CACHE = os.path.join(SAIDA, "_minutos")


class Limitador:
    def __init__(self, por_s):
        self.intervalo, self.prox, self.lock = 1.0 / por_s, 0.0, threading.Lock()

    def espera(self):
        with self.lock:
            agora = time.monotonic()
            t = max(agora, self.prox)
            self.prox = t + self.intervalo
        if t > agora:
            time.sleep(t - agora)


LIM = Limitador(MAX_REQ_S)
_FORA = threading.Event()


def api_no_ar():
    """Testa 1 minuto conhecido (31/10, 10h) com limit=1. True se a API respondeu 200."""
    try:
        req = urllib.request.Request(URL + "?minuto_utc=2026-10-31T13:00:00Z&limit=1&modo=onibus",
                                     headers={"User-Agent": "builders-day-rio/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def espera_api(motivo=""):
    """Pausa TODO o download até a API voltar (testa a cada 60 s), em vez de insistir e travar."""
    if _FORA.is_set():
        while _FORA.is_set():
            time.sleep(5)
        return
    _FORA.set()
    print(f"API fora do ar {motivo}— pausando o download e testando a cada 60 s...", flush=True)
    t = time.time()
    while not api_no_ar():
        time.sleep(60)
        print(f"  ainda fora do ar ({(time.time() - t) / 60:.0f} min)", flush=True)
    print("API voltou — retomando.", flush=True)
    _FORA.clear()


def consulta(params, tentativas=12):
    alvo = URL + "?" + urllib.parse.urlencode(params)
    for i in range(tentativas):
        LIM.espera()
        try:
            req = urllib.request.Request(alvo, headers={"User-Agent": "builders-day-rio/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if "500" in str(e) or "502" in str(e) or "503" in str(e) or "504" in str(e):
                espera_api(f"({e}) ")     # servidor com problema: pausa geral até voltar, sem contar tentativa
                continue
            if i == tentativas - 1:
                raise
            time.sleep(min(60, 10 * (i + 1)))


def baixa_minuto(minuto):
    regs, cursor, pend = [], None, set()
    for _ in range(40):
        p = {"minuto_utc": minuto, "limit": 5000, "modo": "onibus"}
        if cursor:
            p["cursor"] = cursor
        j = consulta(p)
        regs += [{k: r.get(k) for k in CAMPOS} for r in j.get("data", [])]
        pend |= {k for k, v in (j.get("providers_status") or {}).items() if v != "ok"}
        cursor = j.get("next_cursor")
        if not cursor:
            break
    return regs, sorted(pend)


def arq_minuto(dia, minuto):
    return os.path.join(CACHE, dia, minuto.replace(":", "") + ".json.gz")


def tarefa(dia, minuto):
    alvo = arq_minuto(dia, minuto)
    if os.path.exists(alvo):
        return dia, minuto, None, "cache"
    regs, pend = baixa_minuto(minuto)
    tmp = alvo + ".tmp"
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump({"minuto_utc": minuto, "registros": regs, "pendentes": pend}, f, separators=(",", ":"))
    os.replace(tmp, alvo)
    return dia, minuto, len(regs), ",".join(pend)


def minutos_do_dia(dia):
    t0 = dt.datetime.fromisoformat(f"{dia}T{INICIO_UTC}:00+00:00")
    return [(t0 + dt.timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ") for i in range(MINUTOS)]


def monta(dia):
    saida = os.path.join(SAIDA, f"gps-{dia}.jsonl.gz")
    total = vazios = 0
    faltam = []
    with gzip.open(saida, "wt", encoding="utf-8") as g:
        for m in minutos_do_dia(dia):
            if not os.path.exists(arq_minuto(dia, m)):
                faltam.append(m[11:16]); continue
            with gzip.open(arq_minuto(dia, m), "rt", encoding="utf-8") as f:
                o = json.load(f)
            total += len(o["registros"]); vazios += not o["registros"]
            g.write(json.dumps({"minuto_utc": o["minuto_utc"], "registros": o["registros"]},
                               ensure_ascii=False, separators=(",", ":")) + "\n")
    aviso = f" | FALTAM {len(faltam)} minutos (rode de novo para completar): {', '.join(faltam[:10])}" if faltam else ""
    print(f"==> {saida}: {total} registros, {vazios} minutos vazios{aviso}", flush=True)


def main():
    dias = sys.argv[1:] or SABADOS
    for d in dias:
        os.makedirs(os.path.join(CACHE, d), exist_ok=True)
    tarefas = [(d, m) for d in dias for m in minutos_do_dia(d)]
    falta = {d: MINUTOS for d in dias}
    t = time.time(); feitos = 0
    print(f"{len(dias)} sábados x {MINUTOS} min = {len(tarefas)} minutos para baixar", flush=True)
    if not api_no_ar():
        espera_api("(teste inicial) ")
    # em ordem cronológica (dia a dia, minuto a minuto): se parar no meio, o que já veio é contínuo desde o início
    tarefas.sort(key=lambda x: (x[0], x[1]))
    with ThreadPoolExecutor(WORKERS) as ex:
        fut = {ex.submit(tarefa, d, m): (d, m) for d, m in tarefas}
        for f in as_completed(fut):
            d, m = fut[f]
            try:
                _, _, n, info = f.result()
            except Exception as e:
                print(f"FALHOU {m}: {e} (segue; rode de novo depois para completar)", flush=True)
                n, info = None, ""
            else:
                feitos += 1
            falta[d] -= 1
            if n is not None and info != "cache":
                print(f"[{feitos}/{len(tarefas)} | {time.time()-t:.0f}s] {m}: {n} registros {('| incompleto: ' + info) if info else ''}", flush=True)
            if falta[d] == 0:
                monta(d)
    print(f"Pronto em {time.time()-t:.0f}s. Arquivos em {SAIDA}", flush=True)


if __name__ == "__main__":
    main()
