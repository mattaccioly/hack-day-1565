"""API FastAPI de Análise em Tempo Real — Ônibus (SPPO), BRT (MOBI-Rio) e VLT.

Serve tanto como microserviço HTTP (para o Front B2C e painel CCO) quanto como
camada de ferramentas (tools) para o Agente de Triagem (Nível 3) e Agente de Rotina.

Execução local:
    uvicorn monitor_rt.api:app --reload --port 8001
"""
from __future__ import annotations

from contextlib import asynccontextmanager
import functools
import importlib
import logging
import os
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .analisador import _get_previsor, analisar_servico, prever_chegadas_no_ponto
from .coletor import (
    coletar_ao_vivo,
    coletar_replay,
    resumo_modos_ao_vivo,
)
from .contexto import (
    MOTIVO_REPLAY,
    ROTULO_SIMULADO,
    buscar_boletins_cor,
    buscar_chuvas_alerta_rio,
    buscar_clima_open_meteo,
    buscar_dados_rio_resiliente,
    buscar_fogo_cruzado,
    chuvas_proximas,
    eh_replay,
    seguranca_proxima,
    so_estacoes_simuladas,
)
from .gtfs_index import DATA_DIR, IndiceRedeRT
from .gtfs_rt import codificar_feed, montar_feed
from .relogio import RelogioPlataforma
from . import frota_ao_vivo

logger = logging.getLogger("monitor_rt.api")


@functools.lru_cache(maxsize=1)
def get_rede() -> IndiceRedeRT:
    carregar_hist = os.environ.get("MONITOR_RT_SEM_HISTORICO", "0") != "1"
    return IndiceRedeRT(data_dir=DATA_DIR, carregar_historico=carregar_hist)


@functools.lru_cache(maxsize=1)
def get_relogio() -> RelogioPlataforma:
    return RelogioPlataforma(get_rede_fn=get_rede, data_dir=DATA_DIR)


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    get_rede()
    _get_previsor()
    if frota_ao_vivo.habilitada():
        frota_ao_vivo.frota()  # começa a baixar a rede inteira já na subida
    get_relogio().iniciar_background()
    try:
        yield
    finally:
        await get_relogio().encerrar_background()


app = FastAPI(
    title="Monitor RT Mobilidade Rio — Ônibus, BRT e VLT",
    description=(
        "API e ferramentas em tempo real (SMTR + GTFS + Alerta Rio + COR) com suporte "
        "a Modo Ao Vivo e Modo Replay do Builders Day Rio."
    ),
    version="0.2.0",
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class RelogioAcao(BaseModel):
    acao: Literal["avancar", "play", "pausar", "resetar"]
    minutos: int = Field(1, ge=1, le=120)
    fonte: str | None = None
    hora_utc: str | None = None


def _resolver_fonte_hora(fonte: str | None, hora_simulada: str | None) -> tuple[str, str | None]:
    rel = get_relogio()
    fonte_eff = fonte or rel.fonte
    if fonte_eff != "ao_vivo" and hora_simulada is None and fonte_eff == rel.fonte:
        hora_simulada = rel.hora_atual_utc()
    return fonte_eff, hora_simulada


@app.get("/relogio", tags=["Sistema"])
def ler_relogio() -> dict[str, Any]:
    """Retorna o instante atual do relógio único da plataforma (contrato docs/CONTRACTS.md)."""
    return get_relogio().estado()


@app.post("/relogio", tags=["Sistema"])
async def controlar_relogio(req: RelogioAcao) -> dict[str, Any]:
    """Avança, inicia (play), pausa ou reseta o relógio simulado e dispara o laço por minuto."""
    rel = get_relogio()
    try:
        if req.acao == "avancar":
            return await rel.avancar(minutos=req.minutos)
        if req.acao == "play":
            return await rel.play()
        if req.acao == "pausar":
            return await rel.pausar()
        return await rel.resetar(fonte=req.fonte, hora_utc=req.hora_utc)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Parâmetro inválido: {exc}") from exc


def _coletar_gps(
    fonte: str,
    servico: str | None = None,
    modo: str | None = None,
    id_veiculo: str | None = None,
    hora_simulada: str | None = None,
    janela_min: int = 6,
):
    if fonte == "ao_vivo":
        return coletar_ao_vivo(
            servico=servico,
            modo=modo,
            id_veiculo=id_veiculo,
            janela_min=janela_min,
        )
    try:
        return coletar_replay(
            data_dir=DATA_DIR,
            fonte=fonte,
            hora_simulada=hora_simulada,
            servico=servico,
            id_veiculo=id_veiculo,
            janela_min=max(janela_min, 10),
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Parâmetro inválido: {exc}") from exc


@app.get("/health", tags=["Sistema"])
def health() -> dict[str, Any]:
    rede = get_rede()
    return {
        "status": "ok",
        "gtfs_linhas": len(rede.servicos_info),
        "gtfs_pontos": len(rede.stops),
        "gtfs_shapes": len(rede.shapes),
        "trechos_historicos_calibrados": len(rede.med_trecho),
        "modais_suportados": ["onibus", "brt", "vlt"],
        "fonte": get_relogio().fonte,
        "frota_ao_vivo": frota_ao_vivo.frota().estado() if frota_ao_vivo.habilitada() else {"ativo": False},
        "ultimo_ciclo_ao_vivo": get_relogio().ultimo_ciclo_ao_vivo,
    }


@app.get("/rt/modos/resumo", tags=["Visão Geral"])
def modos_resumo() -> dict[str, Any]:
    """Snapshot em tempo real da frota ativa nos 3 modais: ônibus, BRT e VLT."""
    return resumo_modos_ao_vivo()


@app.get("/rt/linhas", tags=["Catálogo GTFS"])
def listar_linhas(
    modo: Literal["onibus", "brt"] | None = Query(None, description="Filtrar por modal GTFS: onibus ou brt"),
    q: str | None = Query(None, description="Busca por número da linha ou nome/bairro"),
    limite: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    """Lista linhas cadastradas no GTFS (SPPO + MOBI-Rio BRT) + linhas fixas do VLT."""
    rede = get_rede()
    itens = rede.listar_linhas(modo=modo, busca=q, limite=limite)
    if modo is None:
        vlt_linhas = [
            {"servico": f"VLT-Linha {i}", "nome_linha": f"VLT Carioca — Linha {i}", "operadora": "VLT Carioca", "modo": "vlt", "qtd_tracados": 0}
            for i in (1, 2, 3, 4)
        ]
        if q:
            vlt_linhas = [x for x in vlt_linhas if q.lower() in x["servico"].lower() or q.lower() in x["nome_linha"].lower()]
        itens = (vlt_linhas + itens)[:limite]
    return {"total": len(itens), "linhas": itens}


@app.get("/rt/linha/{servico}", tags=["Análise Tempo Real"])
def analisar_linha(
    servico: str,
    fonte: str | None = Query(
        None,
        description="'ao_vivo' (API SMTR agora) ou fonte de replay ('caso-adicional', 'linha-629', ...). Omitido usa a fonte ativa de /relogio.",
    ),
    modo: Literal["onibus", "brt", "vlt"] | None = Query(None, description="Opcional: força filtro de modal na API SMTR"),
    hora_simulada: str | None = Query(None, description="Apenas no replay: instante ISO UTC (omitido usa /relogio)"),
    janela_min: int = Query(6, ge=1, le=20, description="Minutos de histórico recente usados para velocidade e retenção"),
    incluir_tracado: bool = Query(False, description="Inclui polilinha (shapes.txt) e lista de paradas para mapa"),
) -> dict[str, Any]:
    """Análise completa em tempo real de uma linha (ônibus, BRT ou VLT): frota, ETAs, engarrafamento, qualidade do dado e eventos."""
    fonte_eff, hora_eff = _resolver_fonte_hora(fonte, hora_simulada)
    rede = get_rede()
    if modo is None:
        if servico.upper().startswith("VLT"):
            modo = "vlt"
        elif servico in rede.servicos_info:
            modo = rede.servicos_info[servico]["modo"]

    t_ref, por_veiculo, meta = _coletar_gps(
        fonte=fonte_eff,
        servico=servico,
        modo=modo if fonte_eff == "ao_vivo" else None,
        hora_simulada=hora_eff,
        janela_min=janela_min,
    )
    return analisar_servico(
        rede=rede,
        servico=servico,
        por_veiculo=por_veiculo,
        t_ref=t_ref,
        meta_coleta=meta,
        incluir_tracado=incluir_tracado,
    )


@app.get("/rt/linha/{servico}/eventos", tags=["Detectores (Nível 2)"])
def eventos_linha(
    servico: str,
    fonte: str | None = Query(None),
    modo: Literal["onibus", "brt", "vlt"] | None = Query(None),
    hora_simulada: str | None = Query(None),
    janela_min: int = Query(8, ge=1, le=20),
) -> dict[str, Any]:
    """Retorna apenas os eventos candidatos detectados na linha (schema compatível com eventos.csv) + qualidade do dado."""
    res = analisar_linha(
        servico=servico,
        fonte=fonte,
        modo=modo,
        hora_simulada=hora_simulada,
        janela_min=janela_min,
        incluir_tracado=False,
    )
    return {
        "servico": res["servico"],
        "modo": res["modo"],
        "referencia_utc": res["referencia_utc"],
        "referencia_rio": res["referencia_rio"],
        "fonte": res["coleta"]["fonte"],
        "qualidade_dado": res["qualidade_dado"],
        "total_eventos": len(res["eventos"]),
        "eventos": res["eventos"],
    }


@app.get("/rt/linha/{servico}/contexto", tags=["Contexto Externo (Agente)"])
def contexto_linha(
    servico: str,
    palavras_extra: str | None = Query(None, description="Termos extras separados por vírgula para buscar nos boletins do COR"),
    simular_estacao: str | None = Query(None, description="Opcional (demo): simula chuva em uma estação do Alerta Rio (ex: Piedade)"),
    simular_mm_15min: float | None = Query(None, ge=0.0, le=100.0, description="Opcional (demo): mm em 15min para a estação simulada"),
    fonte: str | None = Query(None, description="'ao_vivo' ou replay (omitido segue /relogio). Em replay o contexto real fica indisponível (datas trocadas)"),
    hora_simulada: str | None = Query(None, description="Aceito por simetria com as outras rotas; não busca contexto de outra data"),
    raio_seguranca_m: float = Query(1000.0, ge=200.0, le=5000.0, description="Raio em torno do traçado para tiroteios (Fogo Cruzado)"),
) -> dict[str, Any]:
    """Cruza o trajeto da linha com chuva (Alerta Rio), tiroteios (Fogo Cruzado), ocorrências/alagamentos (api.dados.rio com fallback COR) e Open-Meteo.

    Só vale ao vivo. Em replay responde ``disponivel: false`` (ou apenas a chuva simulada e rotulada, se pedida).
    """
    fonte, _ = _resolver_fonte_hora(fonte, hora_simulada)
    rede = get_rede()
    pontos: list[tuple[float, float]] = []
    termos: list[str] = [servico]

    info = rede.servicos_info.get(servico)
    if info:
        for parte in info["nome_linha"].replace("-", " ").split():
            if len(parte) >= 4:
                termos.append(parte)
    for sid in rede.shapes_por_servico.get(servico, []):
        for la, lo in rede.shapes_latlon.get(sid, []):
            pontos.append((la, lo))
        dest = rede.info_shape.get(sid, {}).get("destino", "")
        if dest:
            termos.append(dest)

    # VLT fica no Centro / Zona Portuária
    if not pontos and servico.upper().startswith("VLT"):
        pontos = [(-22.9035, -43.1800), (-22.8950, -43.1920), (-22.9110, -43.1730)]
        termos.extend(["VLT", "Centro", "Rodoviária", "Praça XV"])

    if palavras_extra:
        termos.extend(p.strip() for p in palavras_extra.split(",") if p.strip())

    ponto_medio = pontos[len(pontos) // 2] if pontos else (-22.9068, -43.1729)
    chuva = chuvas_proximas(
        pontos or [ponto_medio],
        limite=3,
        simular_estacao=simular_estacao,
        simular_mm_15min=simular_mm_15min,
    )

    if eh_replay(fonte):
        # Datas dos casos foram trocadas: nada de contexto real de hoje. Só a chuva simulada e rotulada.
        chuva = so_estacoes_simuladas(chuva)
        indisponivel = {"ok": False, "disponivel": False, "motivo": MOTIVO_REPLAY}
        return {
            "servico": servico,
            "fonte": fonte,
            "disponivel": bool(chuva["simulado"]),
            "motivo": None if chuva["simulado"] else MOTIVO_REPLAY,
            "alerta_chuva": chuva.get("alerta_chuva", False),
            "intensidade_chuva_max": chuva.get("intensidade_max", "desconhecida") if chuva["simulado"] else "desconhecida",
            "alerta_seguranca": False,
            "simulado": chuva["simulado"],
            "rotulo": ROTULO_SIMULADO if chuva["simulado"] else None,
            "alerta_rio": chuva if chuva["simulado"] else indisponivel,
            "fogo_cruzado": indisponivel,
            "dados_rio": indisponivel,
            "cor_rio": indisponivel,
            "open_meteo": indisponivel,
        }

    dados_rio = buscar_dados_rio_resiliente()
    cor = buscar_boletins_cor(palavras_chave=list(dict.fromkeys(termos)))
    clima = buscar_clima_open_meteo(ponto_medio[0], ponto_medio[1])
    seguranca = seguranca_proxima(pontos, raio_m=raio_seguranca_m) if pontos else seguranca_proxima([ponto_medio], raio_m=raio_seguranca_m)

    simulado = chuva.get("simulado", False)
    return {
        "servico": servico,
        "fonte": fonte,
        "disponivel": True,
        "alerta_chuva": chuva["alerta_chuva"],
        "intensidade_chuva_max": chuva["intensidade_max"],
        "alerta_seguranca": seguranca.get("alerta_seguranca", False),
        "simulado": simulado,
        "rotulo": ROTULO_SIMULADO if simulado else None,
        "alerta_rio": chuva,
        "fogo_cruzado": seguranca,
        "dados_rio": dados_rio,
        "cor_rio": cor,
        "open_meteo": clima,
    }


@app.get("/rt/linha/{servico}/alternativas", tags=["Passageiro / Espacial", "Decisão CCO / Secretaria"])
def alternativas_linha(
    servico: str,
    stop_id: str | None = Query(None, description="Ponto de embarque de referência (opcional)"),
    lat: float | None = Query(None, description="Latitude de referência caso não informe stop_id"),
    lon: float | None = Query(None, description="Longitude de referência caso não informe stop_id"),
    raio_m: float = Query(400.0, ge=100.0, le=2000.0, description="Raio máximo de caminhada em metros"),
    limite: int = Query(8, ge=1, le=20),
    stop_id_destino: str | None = Query(None, description="Ponto de destino. Com ele, só entram linhas que chegam lá, no sentido certo"),
    destino_lat: float | None = Query(None, description="Latitude do destino caso não informe stop_id_destino"),
    destino_lon: float | None = Query(None, description="Longitude do destino caso não informe stop_id_destino"),
    raio_destino_m: float = Query(400.0, ge=100.0, le=2000.0, description="Caminhada máxima do desembarque até o destino"),
) -> dict[str, Any]:
    """Sugere linhas alternativas (ônibus e BRT) a poucos minutos de caminhada.

    Com destino informado, confere se a linha passa pelo embarque **antes** do desembarque no mesmo traçado
    (destino e sentido). Sem destino, ordena só por pontos em comum e avisa que o destino não foi conferido.
    """
    rede = get_rede()
    return rede.linhas_alternativas(
        servico=servico,
        stop_id=stop_id,
        lat=lat,
        lon=lon,
        raio_m=raio_m,
        limite=limite,
        stop_id_destino=stop_id_destino,
        destino_lat=destino_lat,
        destino_lon=destino_lon,
        raio_destino_m=raio_destino_m,
    )


@app.get("/rt/rotas", tags=["Passageiro / Espacial"])
def planejar_rotas_ab(
    origem_lat: float = Query(..., description="Latitude do ponto de origem (Ponto A)"),
    origem_lon: float = Query(..., description="Longitude do ponto de origem (Ponto A)"),
    destino_lat: float = Query(..., description="Latitude do destino (Ponto B)"),
    destino_lon: float = Query(..., description="Longitude do destino (Ponto B)"),
    raio_m: float = Query(900.0, ge=150.0, le=2000.0, description="Raio máximo de caminhada na origem (m)"),
    raio_destino_m: float = Query(900.0, ge=150.0, le=2000.0, description="Raio máximo de caminhada no destino (m)"),
    raio_baldeacao_m: float = Query(250.0, ge=0.0, le=600.0, description="Caminhada máxima na baldeação (m)"),
    incluir_baldeacao: bool = Query(True, description="Inclui trajetos completos com baldeação quando necessário ou vantajoso"),
    max_baldeacoes: int = Query(2, ge=0, le=2, description="Máximo de baldeações (0=direta, 1 ou 2 baldeações / até 3 linhas)"),
    modo: Literal["onibus", "brt"] | None = Query(None, description="Filtrar modal: onibus ou brt"),
    limite: int = Query(6, ge=1, le=12),
) -> dict[str, Any]:
    """Planeja trajetos completos de A até B (linhas diretas, 1 ou 2 baldeações) na rede GTFS completa do Rio."""
    rede = get_rede()
    return rede.planejar_rotas(
        origem_lat=origem_lat,
        origem_lon=origem_lon,
        destino_lat=destino_lat,
        destino_lon=destino_lon,
        raio_m=raio_m,
        raio_destino_m=raio_destino_m,
        raio_baldeacao_m=raio_baldeacao_m,
        incluir_baldeacao=incluir_baldeacao,
        max_baldeacoes=max_baldeacoes,
        modo=modo,
        limite=limite,
    )


@app.get("/rt/cco/impacto-clima", tags=["Decisão CCO / Secretaria"])
def impacto_clima_cco(
    raio_m: float = Query(1500.0, ge=300.0, le=5000.0, description="Raio ao redor das estações com chuva para mapear linhas afetadas"),
    limite_linhas: int = Query(15, ge=1, le=50),
    simular_estacao: str | None = Query(None, description="Opcional (demo): simula chuva forte em uma estação (ex: Piedade, Jacarepaguá, Copacabana)"),
    simular_mm_15min: float | None = Query(None, ge=0.0, le=100.0, description="Opcional (demo): chuva em mm/15min (ex: 18.0 = muito forte)"),
    fonte: str | None = Query(None, description="'ao_vivo' ou replay (omitido segue /relogio). Em replay só aparece a chuva simulada e rotulada"),
) -> dict[str, Any]:
    """Painel de decisão para a Secretaria/CCO: cruza chuva/alagamentos com as linhas GTFS (ônibus/BRT) impactadas e recomenda ações.

    As recomendações são texto fixo de regra: o agente de triagem escolhe quais valem olhando o estado real das linhas.
    """
    fonte, _ = _resolver_fonte_hora(fonte, None)
    rede = get_rede()
    chuvas = buscar_chuvas_alerta_rio(
        simular_estacao=simular_estacao,
        simular_mm_15min=simular_mm_15min,
    )
    replay = eh_replay(fonte)
    if replay:
        chuvas = so_estacoes_simuladas(chuvas)
        if not chuvas["simulado"]:
            return {
                "fonte": fonte,
                "disponivel": False,
                "motivo": MOTIVO_REPLAY,
                "alerta_operacional": False,
                "simulado": False,
                "rotulo": None,
                "total_zonas_criticas": 0,
                "zonas_afetadas": [],
            }
        dados_rio = {"ok": False, "fallback_ativo": False, "status_endpoints": {}, "ocorrencias_cor": [], "alagamento_15min": [], "alagamento_ia": []}
        cor = {"ok": False, "disponivel": False, "motivo": MOTIVO_REPLAY}
    else:
        dados_rio = buscar_dados_rio_resiliente()
        cor = buscar_boletins_cor(palavras_chave=["chuva", "alagamento", "bolsão", "interdição", "trânsito"])

    ordem = {"sem_chuva": 0, "fraca": 1, "moderada": 2, "forte": 3, "muito_forte": 4}
    zonas_afetadas = []
    for est in chuvas["estacoes"]:
        if ordem.get(est["intensidade"], 0) < 2:
            continue
        linhas_area = rede.linhas_na_area(est["lat"], est["lon"], raio_m=raio_m, limite=limite_linhas)
        brts_corredor = [l["servico"] for l in linhas_area if l["modo"] == "brt"]
        onibus_corredor = [l["servico"] for l in linhas_area if l["modo"] == "onibus"]
        severidade = "critica" if est["intensidade"] in ("forte", "muito_forte") else "atencao"
        recomendacoes = [
            f"Monitorar desvios e buracos de intervalo nas {len(linhas_area)} linhas que cruzam {est['nome']} (raio {round(raio_m)}m).",
            "Acionar agente de triagem para publicar aviso preventivo com margem ampliada de ETA aos passageiros afetados.",
        ]
        if severidade == "critica":
            recomendacoes.append(
                "Avaliar reforço ou realocação de frota em linhas paralelas/troncais fora do ponto de alagamento."
            )
        if brts_corredor:
            recomendacoes.append(
                f"Priorizar comunicação de integração/alternativa via BRT ({', '.join(brts_corredor[:4])}) se a via comum reter."
            )
        zonas_afetadas.append(
            {
                "estacao": est["nome"],
                "lat": est["lat"],
                "lon": est["lon"],
                "lido_em": est["lido_em"],
                "m15_mm": est["m15_mm"],
                "h01_mm": est["h01_mm"],
                "intensidade": est["intensidade"],
                "severidade_operacional": severidade,
                "simulado": est.get("simulado", False),
                "total_linhas_afetadas": len(linhas_area),
                "linhas_onibus_afetadas": onibus_corredor[:10],
                "linhas_brt_afetadas": brts_corredor[:10],
                "detalhe_linhas": linhas_area,
                "recomendacoes_cco": recomendacoes,
            }
        )

    zonas_afetadas.sort(key=lambda z: (-ordem.get(z["intensidade"], 0), -z["m15_mm"], -z["total_linhas_afetadas"]))
    simulado = chuvas.get("simulado", False)
    return {
        "fonte": fonte,
        "disponivel": True,
        "alerta_operacional": len(zonas_afetadas) > 0,
        "simulado": simulado,
        "rotulo": ROTULO_SIMULADO if simulado else None,
        "total_zonas_criticas": len(zonas_afetadas),
        "zonas_afetadas": zonas_afetadas,
        "dados_rio": {
            "ok": dados_rio["ok"],
            "fallback_ativo": dados_rio["fallback_ativo"],
            "status_endpoints": dados_rio["status_endpoints"],
            "qtd_ocorrencias_cor": len(dados_rio["ocorrencias_cor"]),
            "qtd_alagamentos_15min": len(dados_rio["alagamento_15min"]),
            "qtd_alagamentos_ia": len(dados_rio["alagamento_ia"]),
        },
        "boletins_cor": cor,
    }


@app.get("/rt/pontos-proximos", tags=["Passageiro / Espacial"])
def pontos_proximos(
    lat: float = Query(..., description="Latitude WGS84 (ex: -22.8965)"),
    lon: float = Query(..., description="Longitude WGS84 (ex: -43.3522)"),
    raio: float = Query(500.0, ge=50.0, le=3000.0, description="Raio em metros"),
    limite: int = Query(15, ge=1, le=50),
    modo: Literal["onibus", "brt"] | None = Query(None),
) -> dict[str, Any]:
    """Encontra pontos de ônibus e estações BRT próximos a uma coordenada (compatível com contrato B2C)."""
    rede = get_rede()
    pts = rede.pontos_proximos(lat=lat, lon=lon, raio_m=raio, limite=limite, modo=modo)
    return {"lat": lat, "lon": lon, "raio_m": raio, "total": len(pts), "pontos": pts}


@app.get("/rt/ponto/{stop_id}", tags=["Passageiro / Espacial"])
def chegadas_no_ponto(
    stop_id: str,
    servico: str | None = Query(None, description="Filtrar uma linha específica; se omitido, consulta até 5 linhas do ponto"),
    fonte: str | None = Query(None),
    hora_simulada: str | None = Query(None),
    janela_min: int = Query(6, ge=1, le=20),
) -> dict[str, Any]:
    """Prevê os próximos ônibus ou BRTs chegando em um stop_id específico com ETA e margem ±min."""
    fonte_eff, hora_eff = _resolver_fonte_hora(fonte, hora_simulada)
    rede = get_rede()
    if stop_id not in rede.stops:
        raise HTTPException(status_code=404, detail=f"stop_id '{stop_id}' não encontrado no GTFS.")

    # Ao vivo a frota já está em memória: prioriza linhas com veículos ativos e limita pontos-hub
    # para manter a resposta abaixo de 2 s mesmo em corredores com dezenas de linhas.
    if servico:
        linhas_alvo = [servico]
    else:
        todas_ponto = rede.servicos_por_stop.get(stop_id, [])
        if fonte_eff == "ao_vivo":
            max_linhas = max(1, int(os.environ.get("PONTO_MAX_LINHAS_AO_VIVO", "15")))
            if frota_ao_vivo.habilitada() and frota_ao_vivo.frota().pronta:
                ativos = set(frota_ao_vivo.frota().servicos_ativos())
                linhas_ativas = [s for s in todas_ponto if s in ativos]
                linhas_alvo = (linhas_ativas or todas_ponto)[:max_linhas]
            else:
                linhas_alvo = todas_ponto[:max_linhas]
        else:
            linhas_alvo = todas_ponto[:5]
    if not linhas_alvo:
        raise HTTPException(status_code=404, detail=f"Nenhuma linha associada ao stop_id '{stop_id}'.")

    por_servico: dict[str, dict[str, list[dict[str, Any]]]] = {}
    t_ref_final = 0.0
    fonte_lbl = fonte_eff
    for svc in linhas_alvo:
        modo_svc = rede.servicos_info.get(svc, {}).get("modo") if fonte_eff == "ao_vivo" else None
        t_ref, por_v, meta = _coletar_gps(
            fonte=fonte_eff,
            servico=svc,
            modo=modo_svc,
            hora_simulada=hora_eff,
            janela_min=janela_min,
        )
        t_ref_final = max(t_ref_final, t_ref)
        fonte_lbl = meta["fonte"]
        por_servico[svc] = por_v

    return prever_chegadas_no_ponto(rede, stop_id, por_servico, t_ref_final, fonte_lbl)


@app.get("/previsoes", tags=["Passageiro / Espacial"])
def previsoes(
    servico: str = Query(..., description="Linha, ex.: 371"),
    stop_id: str = Query(..., description="Ponto do GTFS"),
    fonte: str | None = Query(None, description="'ao_vivo' ou replay (omitido segue /relogio)"),
    hora_simulada: str | None = Query(None, description="Instante ISO UTC no replay (omitido segue /relogio)"),
) -> dict[str, Any]:
    """Contrato da tela do passageiro: próximas chegadas da linha no ponto, com faixa P10–P90
    (modelo HistGB da frente de modelagem; cai no perfil v1 se o modelo não estiver disponível)."""
    fonte_eff, hora_eff = _resolver_fonte_hora(fonte, hora_simulada)
    r = chegadas_no_ponto(stop_id=stop_id, servico=servico, fonte=fonte_eff, hora_simulada=hora_eff, janela_min=20)
    return {
        "hora_simulada": hora_eff or r.get("referencia_utc"),
        "fonte": r.get("fonte", fonte_eff),
        "servico": servico,
        "stop_id": stop_id,
        "stop_name": r.get("stop_name"),
        "previsoes": [
            {
                "id_veiculo": c["id_veiculo"],
                "stop_id": stop_id,
                "chegada_prevista": c["chegada_prevista_utc"],
                "p10": c.get("p10_utc"),
                "p90": c.get("p90_utc"),
                "eta_min": c["eta_min"],
                "fonte_previsao": c.get("fonte_previsao", "perfil_v1"),
            }
            for c in r.get("proximas_chegadas", [])
        ],
    }


@app.get("/rt/veiculo/{id_veiculo}", tags=["Análise Tempo Real"])
def rastrear_veiculo(
    id_veiculo: str,
    fonte: str | None = Query(None),
    hora_simulada: str | None = Query(None),
    janela_min: int = Query(8, ge=1, le=20),
) -> dict[str, Any]:
    """Rastreia um veículo específico (ônibus, BRT ou VLT), sua posição no traçado, velocidade e ETAs."""
    fonte_eff, hora_eff = _resolver_fonte_hora(fonte, hora_simulada)
    rede = get_rede()
    t_ref, por_v, meta = _coletar_gps(
        fonte=fonte_eff,
        id_veiculo=id_veiculo,
        hora_simulada=hora_eff,
        janela_min=janela_min,
    )
    if id_veiculo not in por_v:
        raise HTTPException(status_code=404, detail=f"Veículo '{id_veiculo}' sem sinal na janela consultada.")
    svc = por_v[id_veiculo][-1]["servico"]
    res = analisar_servico(rede, svc, {id_veiculo: por_v[id_veiculo]}, t_ref, meta, incluir_tracado=False)
    veiculo = res["sentidos"][0]["veiculos"][0] if res["sentidos"] and res["sentidos"][0]["veiculos"] else None
    return {
        "referencia_utc": res["referencia_utc"],
        "referencia_rio": res["referencia_rio"],
        "fonte": meta["fonte"],
        "veiculo": veiculo,
        "eventos_veiculo": res["eventos"],
    }


@app.get("/rt/contexto/rio", tags=["Contexto Externo (Agente)"])
def contexto_rio() -> dict[str, Any]:
    """Panorama em tempo real da cidade: Alerta Rio + api.dados.rio (com fallback automático) + boletins COR."""
    chuvas = buscar_chuvas_alerta_rio()
    com_chuva = [e for e in chuvas["estacoes"] if e["m15_mm"] > 0 or e["h01_mm"] > 0]
    com_chuva.sort(key=lambda e: (-e["m15_mm"], -e["h01_mm"]))
    dados_rio = buscar_dados_rio_resiliente()
    cor = buscar_boletins_cor()
    fogo = buscar_fogo_cruzado()
    return {
        "fogo_cruzado": {
            "ok": fogo["ok"],
            "disponivel": fogo["disponivel"],
            "motivo": fogo.get("motivo"),
            "total": len(fogo["ocorrencias"]),
            "com_transporte_afetado": [o for o in fogo["ocorrencias"] if o["afeta_transporte"]][:10],
            "recentes": fogo["ocorrencias"][:10],
        },
        "alerta_rio": {
            "ok": chuvas["ok"],
            "total_estacoes": len(chuvas["estacoes"]),
            "estacoes_com_chuva": com_chuva,
        },
        "dados_rio": dados_rio,
        "cor_rio": cor,
    }


@app.get("/rt/ferramentas/schema", tags=["Integração Agentes"])
def schema_ferramentas_agente(
    agente: Literal["triagem", "passageiro"] | None = Query(None, description="Devolve só as ferramentas liberadas para esse agente"),
) -> dict[str, Any]:
    """Catálogo JSON Schema de tools pronto para function-calling (Agente de Triagem e Agente do Passageiro).

    Cada ferramenta traz ``agentes``: quem pode usá-la. O agente do passageiro não recebe eventos candidatos
    nem contexto de segurança. Nenhuma ferramenta expõe os parâmetros de simulação: quem simula é a pessoa
    que conduz a demo, direto na rota.
    """
    catalogo = _catalogo_ferramentas()
    if agente:
        catalogo["tools"] = [t for t in catalogo["tools"] if agente in t["agentes"]]
    return catalogo


def _catalogo_ferramentas() -> dict[str, Any]:
    return {
        "versao": "1.1",
        "descricao": "Ferramentas HTTP prontas para uso por agentes LLM (nunca expõe GPS bruto).",
        "tools": [
            {
                "name": "analisar_linha_tempo_real",
                "agentes": ["triagem"],
                "endpoint": "GET /rt/linha/{servico}",
                "description": "Obtém estado atual da linha (ônibus, BRT ou VLT): frota ativa, índice de engarrafamento, qualidade do dado, ETAs e anomalias.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "servico": {"type": "string", "description": "Número/código da linha (ex: '371', '629', '54', 'VLT-Linha 1')"},
                        "fonte": {"type": "string", "default": "ao_vivo", "description": "'ao_vivo' ou replay ('caso-adicional', 'linha-629', etc.)"},
                        "hora_simulada": {"type": "string", "description": "Opcional em replay: ISO 8601 UTC"},
                    },
                    "required": ["servico"],
                },
            },
            {
                "name": "detectar_eventos_linha",
                "agentes": ["triagem"],
                "endpoint": "GET /rt/linha/{servico}/eventos",
                "description": "Lista eventos candidatos (desvio, comboio, buraco, atraso, viagem_nao_saiu) com evidência, confiança e qualidade do dado.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "servico": {"type": "string"},
                        "fonte": {"type": "string", "default": "ao_vivo"},
                        "hora_simulada": {"type": "string"},
                    },
                    "required": ["servico"],
                },
            },
            {
                "name": "consultar_contexto_externo_linha",
                "agentes": ["triagem"],
                "endpoint": "GET /rt/linha/{servico}/contexto",
                "description": "Consulta chuva (Alerta Rio), tiroteios perto do traçado (Fogo Cruzado), alagamentos e boletins do COR para corroborar alertas. Só existe ao vivo: em replay devolve disponivel=false. Se vier simulado=true, o texto do aviso precisa dizer que é simulação.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "servico": {"type": "string"},
                        "fonte": {"type": "string", "default": "ao_vivo", "description": "Repita a mesma fonte usada nas outras ferramentas"},
                        "hora_simulada": {"type": "string"},
                    },
                    "required": ["servico"],
                },
            },
            {
                "name": "buscar_pontos_proximos",
                "agentes": ["triagem", "passageiro"],
                "endpoint": "GET /rt/pontos-proximos",
                "description": "Encontra pontos de ônibus e estações BRT num raio em metros a partir de lat/lon.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "lat": {"type": "number"},
                        "lon": {"type": "number"},
                        "raio": {"type": "number", "default": 500},
                    },
                    "required": ["lat", "lon"],
                },
            },
            {
                "name": "prever_chegadas_no_ponto",
                "agentes": ["triagem", "passageiro"],
                "endpoint": "GET /rt/ponto/{stop_id}",
                "description": "Retorna os próximos veículos chegando em um stop_id específico com ETA, margem de incerteza e status de trânsito.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "stop_id": {"type": "string"},
                        "servico": {"type": "string"},
                        "fonte": {"type": "string", "default": "ao_vivo"},
                        "hora_simulada": {"type": "string"},
                    },
                    "required": ["stop_id"],
                },
            },
            {
                "name": "buscar_linhas_alternativas",
                "agentes": ["triagem", "passageiro"],
                "endpoint": "GET /rt/linha/{servico}/alternativas",
                "description": "Sugere linhas alternativas de ônibus e BRT a poucos minutos de caminhada. Informe o destino (stop_id_destino ou destino_lat/destino_lon) para receber só linhas que chegam lá no sentido certo; sem destino a resposta vem com confere_destino=false e não deve ser prometida ao passageiro.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "servico": {"type": "string"},
                        "stop_id": {"type": "string", "description": "Ponto de embarque"},
                        "lat": {"type": "number"},
                        "lon": {"type": "number"},
                        "raio_m": {"type": "number", "default": 400},
                        "stop_id_destino": {"type": "string"},
                        "destino_lat": {"type": "number"},
                        "destino_lon": {"type": "number"},
                        "raio_destino_m": {"type": "number", "default": 400},
                    },
                    "required": ["servico"],
                },
            },
            {
                "name": "avaliar_impacto_clima_cco",
                "agentes": ["triagem"],
                "endpoint": "GET /rt/cco/impacto-clima",
                "description": "Cruza estações com chuva moderada ou mais forte (Alerta Rio + api.dados.rio/COR) com as linhas GTFS na área. As recomendações são texto fixo de regra: escolha quais valem conferindo o estado real das linhas. Se vier simulado=true, diga isso no aviso.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "raio_m": {"type": "number", "default": 1500},
                        "fonte": {"type": "string", "default": "ao_vivo", "description": "Repita a mesma fonte usada nas outras ferramentas"},
                    },
                },
            },
        ],
    }


def _feed_vehicle_positions(
    fonte: str | None, hora_simulada: str | None, servico: str | None, modo: str | None
) -> dict[str, Any]:
    fonte_eff, hora_eff = _resolver_fonte_hora(fonte, hora_simulada)
    t_ref, por_v, meta = _coletar_gps(
        fonte=fonte_eff, servico=servico, modo=modo, hora_simulada=hora_eff, janela_min=6
    )
    feed = montar_feed(get_rede(), t_ref, por_v, modo=modo)
    feed["_fonte"] = meta["fonte"]
    return feed


@app.get("/gtfs-rt/vehicle-positions", tags=["GTFS-realtime"])
def gtfs_rt_vehicle_positions(
    fonte: str | None = Query(None, description="ao_vivo, caso-adicional, ...; padrão: a do relógio"),
    hora_simulada: str | None = Query(None, description="ISO UTC; padrão: instante do relógio"),
    servico: str | None = Query(None),
    modo: str | None = Query(None, description="onibus, brt ou vlt"),
) -> Response:
    """Feed GTFS-realtime (protobuf) de Vehicle Positions no instante do relógio da plataforma."""
    feed = _feed_vehicle_positions(fonte, hora_simulada, servico, modo)
    return Response(
        content=codificar_feed(feed),
        media_type="application/x-protobuf",
        headers={"X-Fonte": feed["_fonte"], "X-Referencia-UTC": feed["_referencia_utc"]},
    )


@app.get("/gtfs-rt/vehicle-positions.json", tags=["GTFS-realtime"])
def gtfs_rt_vehicle_positions_json(
    fonte: str | None = Query(None),
    hora_simulada: str | None = Query(None),
    servico: str | None = Query(None),
    modo: str | None = Query(None),
) -> dict[str, Any]:
    """Mesmo feed em JSON (formato GTFS-RT), para depurar e para os agentes."""
    return _feed_vehicle_positions(fonte, hora_simulada, servico, modo)


def _integrar_frentes_e_estaticos(target_app: FastAPI) -> None:
    """Inclui roteadores das Frentes 2 (triagem) e 3 (passageiro) e arquivos estáticos de web/ (Tarefa 1.5)."""
    for modulo, attr in (("triagem.router", "router"), ("passageiro.router", "router")):
        try:
            mod = importlib.import_module(modulo)
            router = getattr(mod, attr, None)
            if router is not None:
                target_app.include_router(router)
                logger.info("Roteador integrado: %s", modulo)
        except ModuleNotFoundError:
            pass
        except Exception:
            logger.exception("Falha ao integrar roteador opcional %s", modulo)

    web_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "web"))
    if os.path.isdir(web_dir):
        target_app.mount("/", StaticFiles(directory=web_dir, html=True), name="web_static")
        logger.info("Arquivos estáticos montados a partir de %s", web_dir)


_integrar_frentes_e_estaticos(app)
