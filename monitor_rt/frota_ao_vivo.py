"""Frota ao vivo: um coletor de fundo que baixa a rede inteira da SMTR uma vez por minuto.

Sem ele, cada consulta ao vivo (linha, ponto, veículo) fazia de 6 a 30 idas à API da SMTR, e
a do minuto corrente vinha vazia (a SMTR só fecha o minuto com 1 a 2 min de atraso). Com ele:

- uma thread baixa o último minuto fechado de ônibus, BRT e VLT (cerca de 14 mil registros,
  2.700 veículos e 350 linhas num sábado à tarde), com todas as páginas;
- guarda uma janela deslizante (padrão 12 min) já saneada e indexada por linha e por veículo;
- toda consulta ao vivo lê dessa janela em memória, para qualquer linha da rede.

Variáveis: FROTA_AO_VIVO=0 desliga (volta à coleta por consulta); FROTA_JANELA_MIN (12);
FROTA_BACKFILL_MIN (6, minutos anteriores baixados ao subir).
"""
from __future__ import annotations

import collections
import logging
import os
import threading
import time
from typing import Any

import httpx

from .coletor import SMTR_API_URL, _HTTP_HEADERS, _sanear_registro, parse_iso_utc, to_iso_utc

log = logging.getLogger("monitor_rt.frota_ao_vivo")

MODOS = ("onibus", "brt", "vlt")


class FrotaAoVivo:
    def __init__(self) -> None:
        self.janela_min = max(3, int(os.environ.get("FROTA_JANELA_MIN", "12")))
        self.backfill_min = max(0, int(os.environ.get("FROTA_BACKFILL_MIN", "6")))
        self._minutos: dict[float, list[dict[str, Any]]] = {}  # minuto_ts -> registros saneados
        self._por_servico: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self._por_veiculo: dict[str, list[dict[str, Any]]] = {}
        self._ultimo_minuto: float = 0.0
        self._atualizado_em: float = 0.0
        self._erros: collections.deque[str] = collections.deque(maxlen=20)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._novo_minuto = threading.Condition()

    # ------------------------------------------------------------------ coleta
    def _baixar_minuto(self, cliente: httpx.Client, minuto_ts: float) -> list[dict[str, Any]] | None:
        """Todas as páginas de um minuto, nos 3 modos. None se a SMTR ainda não fechou o minuto."""
        minuto_iso = to_iso_utc(minuto_ts)
        regs: list[dict[str, Any]] = []
        vazio_onibus = False
        for modo in MODOS:
            cursor = None
            for _pag in range(10):
                params: dict[str, Any] = {"limit": 5000, "minuto_utc": minuto_iso, "modo": modo}
                if cursor:
                    params["cursor"] = cursor
                payload = None
                for tentativa in range(4):  # a SMTR responde 503 em rajadas
                    try:
                        resp = cliente.get(SMTR_API_URL, params=params)
                        resp.raise_for_status()
                        payload = resp.json()
                        break
                    except Exception as exc:
                        if tentativa == 3:
                            raise
                        log.debug("SMTR %s %s: %s; nova tentativa", modo, minuto_iso, exc)
                        time.sleep(1.5 * (tentativa + 1))
                dados = payload.get("data") or []
                m_ts = parse_iso_utc(payload["minuto_utc"]) if payload.get("minuto_utc") else minuto_ts
                for item in dados:
                    s = _sanear_registro(item, m_ts)
                    if s:
                        regs.append(s)
                if modo == "onibus" and _pag == 0:
                    # a SMTR responde o minuto enquanto fornecedores ainda estão "pending":
                    # guardar isso deixaria o minuto pela metade para sempre
                    status = payload.get("providers_status") or {}
                    incompleto = any(str(v).lower() != "ok" for v in status.values())
                    velho = time.time() - minuto_ts > 240
                    if not dados or (incompleto and not velho):
                        vazio_onibus = True
                cursor = payload.get("next_cursor")
                if not cursor:
                    break
                time.sleep(0.3)
                if vazio_onibus:
                    break
            if vazio_onibus:
                return None  # minuto ainda "pending" na SMTR
        return regs

    def _guardar(self, minuto_ts: float, regs: list[dict[str, Any]]) -> None:
        with self._lock:
            self._minutos[minuto_ts] = regs
            corte = max(self._minutos) - (self.janela_min - 1) * 60.0
            for m in [m for m in self._minutos if m < corte]:
                del self._minutos[m]
            por_v: dict[str, dict[float, dict[str, Any]]] = collections.defaultdict(dict)
            for m in sorted(self._minutos):
                for r in self._minutos[m]:
                    por_v[r["id_veiculo"]][r["t"]] = r
            por_veiculo = {vid: [d[t] for t in sorted(d)] for vid, d in por_v.items()}
            por_servico: dict[str, dict[str, list[dict[str, Any]]]] = collections.defaultdict(dict)
            for vid, lst in por_veiculo.items():
                # o serviço do registro mais recente vale para a janela inteira do veículo
                svc = lst[-1]["servico"]
                if svc:
                    por_servico[svc][vid] = [r for r in lst if r["servico"] == svc] or lst
            self._por_veiculo = por_veiculo
            self._por_servico = dict(por_servico)
            self._ultimo_minuto = max(self._minutos)
            self._atualizado_em = time.time()
        with self._novo_minuto:
            self._novo_minuto.notify_all()

    def _laco(self) -> None:
        with httpx.Client(timeout=30.0, headers=_HTTP_HEADERS) as cliente:
            pendentes_backfill: list[float] = []
            adiados: dict[float, float] = {}  # minuto ainda "pending" na SMTR -> quando tentar de novo
            while not self._parar.is_set():
                agora = time.time()
                base = int(agora // 60) * 60.0
                alvo = None
                for atraso in (1, 2, 3):
                    m = base - atraso * 60.0
                    if m in self._minutos:
                        if atraso == 1:
                            break  # o último minuto fechado já está guardado
                        continue
                    if adiados.get(m, 0.0) > agora:
                        continue
                    alvo = m
                    break
                if alvo is None and pendentes_backfill:
                    alvo = pendentes_backfill.pop(0)
                if alvo is None:
                    prox = min([t for t in adiados.values() if t > agora] or [base + 60.0 + 45.0])
                    self._parar.wait(max(3.0, prox - time.time()))
                    continue
                try:
                    t0 = time.time()
                    regs = self._baixar_minuto(cliente, alvo)
                    if regs is None:
                        adiados[alvo] = time.time() + 12.0
                        for m in [m for m in adiados if m < base - 600]:
                            del adiados[m]
                        continue
                    self._guardar(alvo, regs)
                    log.info("frota ao vivo: minuto %s com %d registros (%.1f s)", to_iso_utc(alvo), len(regs), time.time() - t0)
                    if not pendentes_backfill and len(self._minutos) == 1 and self.backfill_min:
                        pendentes_backfill = [alvo - k * 60.0 for k in range(1, self.backfill_min + 1)]
                except Exception as exc:
                    self._erros.append(f"{to_iso_utc(time.time())} {to_iso_utc(alvo)}: {type(exc).__name__}: {exc}")
                    log.warning("frota ao vivo falhou em %s: %s", to_iso_utc(alvo), exc)
                    self._parar.wait(15.0)

    def iniciar(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._parar.clear()
        self._thread = threading.Thread(target=self._laco, name="frota-ao-vivo", daemon=True)
        self._thread.start()

    def parar(self) -> None:
        self._parar.set()

    # ------------------------------------------------------------------ leitura
    @property
    def pronta(self) -> bool:
        return bool(self._minutos)

    def esperar_pronta(self, timeout_s: float) -> bool:
        fim = time.time() + timeout_s
        with self._novo_minuto:
            while not self.pronta and time.time() < fim:
                self._novo_minuto.wait(timeout=max(0.1, fim - time.time()))
        return self.pronta

    def referencia(self) -> float:
        """Instante de referência da janela: o fim do último minuto fechado."""
        return self._ultimo_minuto + 60.0

    def servicos_ativos(self) -> list[str]:
        with self._lock:
            return sorted(self._por_servico)

    def snapshot(
        self,
        servico: str | None = None,
        modo: str | None = None,
        id_veiculo: str | None = None,
        janela_min: int = 6,
    ) -> tuple[float, dict[str, list[dict[str, Any]]], dict[str, Any]]:
        # A previsão é para AGORA (quem está no ponto); o dado mais novo tem 1 a 2 min, e a
        # margem de incerteza já cresce quando o último GPS do veículo passa de 90 s.
        t_ref = max(time.time(), self.referencia())
        t_ini = self.referencia() - max(1, janela_min) * 60.0
        with self._lock:
            if id_veiculo:
                base = {id_veiculo: self._por_veiculo.get(id_veiculo, [])}
            elif servico:
                base = self._por_servico.get(servico, {})
            else:
                base = self._por_veiculo
            out: dict[str, list[dict[str, Any]]] = {}
            n = 0
            for vid, regs in base.items():
                sel = [r for r in regs if r["t"] >= t_ini and (not modo or r["modo"] == modo)]
                if sel:
                    out[vid] = sel
                    n += len(sel)
        meta = {
            "fonte": "ao_vivo",
            "janela_min": janela_min,
            "registros_saneados": n,
            "veiculos_unicos": len(out),
            "erros_coleta": [],
            "coletor": "frota_ao_vivo",
            "minuto_mais_recente_utc": to_iso_utc(self._ultimo_minuto) if self._ultimo_minuto else None,
        }
        return t_ref, out, meta

    def estado(self) -> dict[str, Any]:
        with self._lock:
            return {
                "ativo": bool(self._thread and self._thread.is_alive()),
                "pronta": self.pronta,
                "minutos_na_janela": len(self._minutos),
                "minuto_mais_recente_utc": to_iso_utc(self._ultimo_minuto) if self._ultimo_minuto else None,
                "atualizado_ha_s": round(time.time() - self._atualizado_em, 1) if self._atualizado_em else None,
                "veiculos": len(self._por_veiculo),
                "linhas": len(self._por_servico),
                "por_modo": dict(collections.Counter(regs[-1]["modo"] for regs in self._por_veiculo.values())),
                "erros_recentes": list(self._erros)[-5:],
            }


_FROTA: FrotaAoVivo | None = None
_FROTA_LOCK = threading.Lock()


def habilitada() -> bool:
    return os.environ.get("FROTA_AO_VIVO", "1") != "0"


def frota() -> FrotaAoVivo:
    """Singleton; a thread sobe na primeira chamada."""
    global _FROTA
    with _FROTA_LOCK:
        if _FROTA is None:
            _FROTA = FrotaAoVivo()
        _FROTA.iniciar()
        return _FROTA
