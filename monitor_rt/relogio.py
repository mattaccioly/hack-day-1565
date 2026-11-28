"""Relógio único e laço por minuto em replay (Tarefa 1.2 — docs/CONTRACTS.md).

Contrato:
    GET  /relogio -> {"agora_utc": "...", "agora_rio": "11:05", "fonte": "caso-adicional", "rodando": true}
    POST /relogio <- {"acao": "avancar" | "play" | "pausar", "minutos": 1}

A cada minuto avançado (manual ou no modo play), o laço roda os detectores sobre o
estado da rede no instante atual, deduplica por id_evento e chama
`triagem.processar(eventos, agora_utc)` via `ponte_triagem`.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import time
from typing import Any

from .analisador import analisar_servico
from .coletor import (
    _carregar_arquivo_replay,
    _resolver_arquivo_replay,
    coletar_replay,
    parse_iso_utc,
    to_iso_utc,
)
from .gtfs_index import DATA_DIR, IndiceRedeRT
from .ponte_triagem import notificar_triagem

logger = logging.getLogger("monitor_rt.relogio")


def _hora_rio_hhmm(ts_utc: float) -> str:
    rio = dt.datetime.fromtimestamp(round(ts_utc), dt.timezone.utc) - dt.timedelta(hours=3)
    return rio.strftime("%H:%M")


class RelogioPlataforma:
    """Controla o tempo de referência do sistema e o laço por minuto em replay."""

    def __init__(
        self,
        get_rede_fn,
        data_dir: str = DATA_DIR,
        fonte_inicial: str | None = None,
        intervalo_real_s: float | None = None,
    ) -> None:
        self._get_rede = get_rede_fn
        self.data_dir = data_dir
        self.intervalo_real_s = max(
            0.5,
            float(intervalo_real_s if intervalo_real_s is not None else os.environ.get("RELOGIO_INTERVALO_S", "4.0")),
        )
        # Padrão: a rede inteira ao vivo (API SMTR). Os replays do desafio seguem como cenários.
        self.fonte: str = fonte_inicial or os.environ.get("RELOGIO_FONTE_PADRAO", "ao_vivo")
        self.rodando: bool = False
        self.t_inicio: float = 0.0
        self.t_fim: float = 0.0
        self.agora_ts: float = 0.0
        self.servicos_fonte: list[str] = []
        self._eventos_enviados: set[str] = set()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[Any] | None = None
        self._ultimo_tick_wall: float = 0.0
        self._ultimo_resultado_ponte: dict[str, Any] | None = None
        self._ultimo_minuto_ao_vivo: float = 0.0  # minuto da frota já passado pelos detectores
        self.ultimo_ciclo_ao_vivo: dict[str, Any] | None = None

        self._configurar_fonte(self.fonte)

    def _configurar_fonte(self, fonte: str, hora_utc: str | None = None) -> None:
        self.fonte = fonte
        self._eventos_enviados.clear()
        self._ultimo_resultado_ponte = None

        if fonte == "ao_vivo":
            agora = time.time()
            self.t_inicio = agora
            self.t_fim = float("inf")
            self.agora_ts = agora
            self.servicos_fonte = []
            self._ultimo_minuto_ao_vivo = 0.0
            # ao vivo o laço roda sozinho a cada minuto novo da frota (RELOGIO_AO_VIVO_AUTO=0 desliga)
            self.rodando = os.environ.get("RELOGIO_AO_VIVO_AUTO", "1") != "0"
            return

        caminho = _resolver_arquivo_replay(self.data_dir, fonte)
        por_v, t_min, t_max = _carregar_arquivo_replay(caminho)
        self.t_inicio = t_min
        self.t_fim = t_max + 60.0
        servicos = sorted({r["servico"] for regs in por_v.values() for r in regs if r.get("servico")})
        self.servicos_fonte = servicos

        if hora_utc:
            ts = parse_iso_utc(hora_utc)
            self.agora_ts = min(max(ts, self.t_inicio + 60.0), self.t_fim)
        else:
            # Começa 10 min após o início da janela para já haver trajetória para velocidade/retenção
            self.agora_ts = min(self.t_inicio + 10 * 60.0, self.t_fim)

    def estado(self) -> dict[str, Any]:
        ts = time.time() if self.fonte == "ao_vivo" else self.agora_ts
        return {
            "agora_utc": to_iso_utc(ts),
            "agora_rio": _hora_rio_hhmm(ts),
            "fonte": self.fonte,
            "rodando": self.rodando,
        }

    def hora_atual_utc(self) -> str:
        ts = time.time() if self.fonte == "ao_vivo" else self.agora_ts
        return to_iso_utc(ts)

    def _executar_minuto_ao_vivo(self) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Detectores sobre TODAS as linhas com veículo na rua agora (frota ao vivo da SMTR)."""
        from . import frota_ao_vivo

        agora_utc = to_iso_utc(time.time())
        if not frota_ao_vivo.habilitada():
            return [], notificar_triagem([], agora_utc)
        fr = frota_ao_vivo.frota()
        if not fr.pronta:
            return [], notificar_triagem([], agora_utc)
        rede: IndiceRedeRT = self._get_rede()
        t0 = time.time()
        minuto = fr.referencia()
        # Só linhas que existem no GTFS (ou o VLT): a SMTR manda "servico" vazio, "0" e códigos de
        # garagem, que não têm traçado e custam caro na inferência.
        servicos = [s for s in fr.servicos_ativos() if s in rede.servicos_info or s.upper().startswith("VLT")]
        novos: list[dict[str, Any]] = []
        por_tipo: dict[str, int] = {}
        for svc in servicos:
            try:
                t_ref, por_v, meta = fr.snapshot(servico=svc, janela_min=10)
                if not por_v:
                    continue
                res = analisar_servico(rede=rede, servico=svc, por_veiculo=por_v, t_ref=t_ref,
                                       meta_coleta=meta, incluir_tracado=False, usar_modelo=False)
            except Exception:
                logger.exception("detectores ao vivo falharam na linha %s", svc)
                continue
            for ev in res.get("eventos", []):
                eid = ev.get("id_evento")
                if eid and eid not in self._eventos_enviados:
                    self._eventos_enviados.add(eid)
                    novos.append(ev)
                    por_tipo[ev.get("tipo", "?")] = por_tipo.get(ev.get("tipo", "?"), 0) + 1
        if len(self._eventos_enviados) > 50000:
            self._eventos_enviados.clear()
        t_det = time.time() - t0
        agora_utc = to_iso_utc(time.time())
        ponte = notificar_triagem(novos, agora_utc)
        self._ultimo_resultado_ponte = ponte
        self._ultimo_minuto_ao_vivo = minuto
        self.ultimo_ciclo_ao_vivo = {
            "agora_utc": agora_utc,
            "minuto_gps_utc": to_iso_utc(minuto - 60.0),
            "linhas_analisadas": len(servicos),
            "eventos_novos": len(novos),
            "eventos_por_tipo": por_tipo,
            "detectores_s": round(t_det, 1),
            "total_s": round(time.time() - t0, 1),
        }
        logger.info("ciclo ao vivo: %s", self.ultimo_ciclo_ao_vivo)
        return novos, ponte

    def _executar_minuto_sync(self, ts_alvo: float) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        agora_utc = to_iso_utc(ts_alvo)
        if self.fonte == "ao_vivo":
            return self._executar_minuto_ao_vivo()

        rede: IndiceRedeRT = self._get_rede()
        servicos = self.servicos_fonte or ["371"]
        novos: list[dict[str, Any]] = []

        for svc in servicos:
            t_ref, por_v, meta = coletar_replay(
                data_dir=self.data_dir,
                fonte=self.fonte,
                hora_simulada=agora_utc,
                servico=svc,
                janela_min=10,
            )
            if not por_v and svc not in rede.shapes_por_servico:
                continue
            res = analisar_servico(
                rede=rede,
                servico=svc,
                por_veiculo=por_v,
                t_ref=t_ref,
                meta_coleta=meta,
                incluir_tracado=False,
                usar_modelo=False,
            )
            for ev in res.get("eventos", []):
                eid = ev.get("id_evento")
                if eid and eid not in self._eventos_enviados:
                    self._eventos_enviados.add(eid)
                    novos.append(ev)

        ponte = notificar_triagem(novos, agora_utc)
        self._ultimo_resultado_ponte = ponte
        return novos, ponte

    async def avancar(self, minutos: int = 1) -> dict[str, Any]:
        passos = max(1, min(int(minutos), 120))
        async with self._lock:
            total_novos = 0
            for _ in range(passos):
                if self.fonte == "ao_vivo":
                    self.agora_ts = time.time()
                    novos, _ = await asyncio.to_thread(self._executar_minuto_sync, self.agora_ts)
                    total_novos += len(novos)
                    break
                if self.agora_ts >= self.t_fim:
                    self.rodando = False
                    break
                self.agora_ts = min(self.agora_ts + 60.0, self.t_fim)
                novos, _ = await asyncio.to_thread(self._executar_minuto_sync, self.agora_ts)
                total_novos += len(novos)
                if self.agora_ts >= self.t_fim:
                    self.rodando = False
                    break
            self._ultimo_tick_wall = time.monotonic()
            out = self.estado()
            out["eventos_novos"] = total_novos
            return out

    async def play(self) -> dict[str, Any]:
        async with self._lock:
            if self.fonte != "ao_vivo" and self.agora_ts >= self.t_fim:
                self._configurar_fonte(self.fonte)
            self.rodando = True
            self._ultimo_tick_wall = time.monotonic()
            return self.estado()

    async def pausar(self) -> dict[str, Any]:
        async with self._lock:
            self.rodando = False
            return self.estado()

    async def resetar(self, fonte: str | None = None, hora_utc: str | None = None) -> dict[str, Any]:
        async with self._lock:
            self.rodando = False
            self._configurar_fonte(fonte or self.fonte, hora_utc=hora_utc)
            return self.estado()

    async def _loop_background(self) -> None:
        while True:
            try:
                await asyncio.sleep(0.25)
                if not self.rodando:
                    continue
                if self.fonte == "ao_vivo":
                    # um ciclo por minuto novo que a frota ao vivo baixou
                    from . import frota_ao_vivo

                    if frota_ao_vivo.habilitada():
                        fr = frota_ao_vivo.frota()
                        if fr.pronta and fr.referencia() > self._ultimo_minuto_ao_vivo and not self._lock.locked():
                            await self.avancar(1)
                    continue
                if (time.monotonic() - self._ultimo_tick_wall) >= self.intervalo_real_s:
                    await self.avancar(1)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("Erro no laço por minuto do relógio")
                await asyncio.sleep(1.0)

    def iniciar_background(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop_background())

    async def encerrar_background(self) -> None:
        self.rodando = False
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
