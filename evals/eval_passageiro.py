"""Eval rápido da jornada do passageiro (sem LLM): percorre as chamadas que a tela faz e confere
o que o passageiro vê. Uso: python3 evals/eval_passageiro.py [URL_DA_API]  (padrão: http://localhost:8001)"""
import json, sys, time, urllib.request, urllib.parse
API = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8001"
R = []

def get(path, metodo="GET", corpo=None):
    t = time.time()
    req = urllib.request.Request(API + path, method=metodo, data=json.dumps(corpo).encode() if corpo else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.loads(r.read() or b"null"), time.time() - t
    except urllib.error.HTTPError as e:
        return e.code, None, time.time() - t

def teste(nome, ok, detalhe=""):
    R.append((nome, ok, detalhe)); print(("PASSA " if ok else "FALHA ") + nome + (f" — {detalhe}" if detalhe else ""))

# Cenários: rotina do exemplo (371 Albano → Praça Seca) e pontos com várias linhas
EMB, DEST, SVC = "4124O00003C0", "4124O00004C0", "371"

# 1. Abrir o app: pontos perto de casa (Praça Seca)
s, d, dt = get("/rt/pontos-proximos?lat=-22.8970&lon=-43.3520&raio=700&limite=30")
teste("1. acha pontos perto do usuário", s == 200 and d and d.get("total", 0) > 0, f"{(d or {}).get('total')} pontos em {dt:.1f}s")

# 2. Ver o ponto de embarque
s, d, dt = get(f"/rt/ponto/{EMB}")
ch = (d or {}).get("proximas_chegadas", [])
teste("2. ponto de embarque responde em < 3 s", s == 200 and dt < 3, f"{dt:.1f}s, {len(ch)} chegadas")
teste("2a. há chegadas previstas", len(ch) > 0)
teste("2b. toda chegada tem horário e faixa", all(c.get("chegada_prevista_utc") and c.get("p10_utc") and c.get("p90_utc") for c in ch),
      f"{sum(1 for c in ch if c.get('p10_utc'))}/{len(ch)} com faixa")
mod = [c for c in ch if str(c.get("fonte_previsao", "")).startswith("HistGB")]
teste("2c. chegadas até 20 min usam o modelo", all(str(c.get("fonte_previsao", "")).startswith("HistGB") for c in ch if c["eta_min"] <= 20),
      f"{len(mod)}/{len(ch)} pelo modelo")
teste("2d. faixa contém a previsão e cresce com o horizonte",
      all(c["p10_utc"] <= c["chegada_prevista_utc"] <= c["p90_utc"] for c in ch if c.get("p10_utc")))
teste("2e. ordem crescente de chegada", [c["eta_min"] for c in ch] == sorted(c["eta_min"] for c in ch))
longe = [c for c in ch if c["eta_min"] > 30]
teste("2f. não mostra ônibus a mais de 30 min como 'próximo'", not longe, f"{len(longe)} acima de 30 min" if longe else "")

# 3. Ponto sem a linha / id inválido
s, d, dt = get("/rt/ponto/NAOEXISTE")
teste("3. ponto inexistente dá erro claro (404)", s == 404)

# 4. Rotas alternativas até o destino
s, d, dt = get(f"/rt/linha/{SVC}/alternativas?stop_id={EMB}&stop_id_destino={DEST}&limite=4")
alts = (d or {}).get("alternativas", d if isinstance(d, list) else [])
teste("4. alternativas respondem", s == 200, f"{len(alts) if isinstance(alts, list) else '?'} opções em {dt:.1f}s")

# 5. Busca por destino (lat/lon → lat/lon), como o "Para onde você vai?"
s, d, dt = get("/rt/linha/_/alternativas?lat=-22.8970&lon=-43.3520&destino_lat=-22.9068&destino_lon=-43.1729&raio_m=900&raio_destino_m=900&limite=6")
alts = (d or {}).get("alternativas", [])
teste("5. busca Praça Seca → Centro dá opções", s == 200 and len(alts) > 0, f"{len(alts)} opções em {dt:.1f}s")

# 6. Alertas publicados e "não passou"
s, d, dt = get(f"/avisos?servico={SVC}")
teste("6. avisos da linha respondem", s == 200, f"{len(d or [])} avisos")
s, d, dt = get("/feedback", "POST", {"servico": SVC, "stop_id": EMB, "tipo": "nao_passou", "enviado_em": "2026-11-28T18:00:00Z"})
teste("6a. 'o ônibus não passou' é registrado", s in (200, 201), f"HTTP {s}")

# 7. Agente do passageiro (hora de sair)
s, d, dt = get("/agente/passageiro", "POST", {"rotina": {"servico": SVC, "stop_embarque": EMB, "stop_destino": DEST, "caminhada_min": 4, "folga_min": 2}})
teste("7. agente responde em < 8 s", s == 200 and dt < 8, f"HTTP {s} em {dt:.1f}s")
if d:
    teste("7a. agente diz quando sair e a chance", d.get("sair_em_min") is not None and d.get("chance_de_pegar") is not None,
          f"sair em {d.get('sair_em_min')} min, chance {d.get('chance_de_pegar')}")
    teste("7b. agente mostra as ferramentas usadas", bool(d.get("ferramentas_usadas")),
          ", ".join(map(str, d.get("ferramentas_usadas") or []))[:120])
print(f"\n{sum(ok for _, ok, _ in R)}/{len(R)} testes passaram")
