"""Médias, mínimos e picos ao longo do tempo, do servidor e de cada app.

As leituras se somam na memória em blocos de poucos minutos e vão para o disco de tempo em tempo:
uma semana de um servidor com 50 apps cabe em poucos MB (ver history.py).
"""
from __future__ import annotations


from __future__ import annotations
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import docker

import app_control
from host_helper import LABEL as HELPER_LABEL

HOST = ""  # escopo do servidor; os demais são nomes de apps
HOST_BUCKET = 300
APP_BUCKET = 900
FLUSH_EVERY = 300
APP_SAMPLE_EVERY = 60
PENDING_MAX = 86400  # sem conseguir gravar, guarda na memória só o último dia
# Período -> (duração, passo dos pontos do servidor, passo dos pontos dos apps)
RANGES = {"24h": (86400, HOST_BUCKET, APP_BUCKET), "7d": (7 * 86400, 3600, 3600), "30d": (30 * 86400, 6 * 3600, 6 * 3600)}

# Tráfego que também passa por uma interface física: somar os dois contaria em dobro.
VIRTUAL_PREFIXES = ("tailscale", "wg", "tun", "tap", "zt", "bond", "team", "vmbr", "dummy", "ifb", "cni", "flannel", "cali")


def physical(names) -> set[str]:
    """Interfaces a somar no tráfego do servidor. Se todas parecem virtuais, valem todas."""
    names = set(names)
    return {n for n in names if not n.startswith(VIRTUAL_PREFIXES) and "." not in n} or names


class Recorder:
    def __init__(self, store):
        self._store, self._lock = store, threading.Lock()
        self._pending: dict[tuple, list[float]] = {}

    def add(self, scope: str, values: dict[str, float | None], seconds: float, now: float) -> None:
        """values valeu durante os últimos seconds. Taxas em bytes por segundo dão o total de bytes."""
        bucket = HOST_BUCKET if scope == HOST else APP_BUCKET
        ts = int(now) // bucket * bucket
        with self._lock:
            for metric, value in values.items():
                if value is None:
                    continue
                item = self._pending.get((scope, metric, ts))
                if item is None:
                    self._pending[(scope, metric, ts)] = [seconds, value, value * seconds, value]
                else:
                    item[0] += seconds
                    item[1] = min(item[1], value)
                    item[2] += value * seconds
                    item[3] = max(item[3], value)

    def flush(self) -> None:
        with self._lock:
            if not self._pending:
                return
            try:
                self._store.add_samples([(*key, *item) for key, item in self._pending.items()])
                self._pending = {}
            except sqlite3.Error as exc:
                # Disco cheio, por exemplo: tenta de novo depois, e os gráficos mostram o que já existe.
                print(f"[historico] não gravou as métricas: {exc}", flush=True)
                oldest = max(ts for _, _, ts in self._pending) - PENDING_MAX
                self._pending = {k: v for k, v in self._pending.items() if k[2] >= oldest}

    def series(self, scope: str, period: str, now: float | None = None) -> dict:
        """Pontos [instante, média, mínimo, pico] por métrica e o resumo do período."""
        now = now or time.time()
        length, host_step, app_step = RANGES[period]
        step = host_step if scope == HOST else app_step
        start = int(now - length) // step * step
        self.flush()
        series = {}
        for r in self._store.samples(scope, start, step):
            points = series.setdefault(r["metric"], {"points": []})["points"]
            points.append([r["t"], round(r["total"] / r["secs"], 2), round(r["lo"], 2), round(r["hi"], 2)])
        for r in self._store.sample_totals(start, scope):
            series[r["metric"]].update(_summary(r))
        return {"start": start, "end": int(now), "step": step, "series": series}

    def apps(self, period: str, now: float | None = None) -> dict[str, dict]:
        """Resumo do período para cada app."""
        now = now or time.time()
        length, _, step = RANGES[period]
        self.flush()
        result: dict[str, dict] = {}
        for r in self._store.sample_totals(int(now - length) // step * step):
            if r["scope"] != HOST:
                result.setdefault(r["scope"], {})[r["metric"]] = _summary(r)
        return result


def _summary(row) -> dict:
    return {"min": round(row["lo"], 2), "avg": round(row["total"] / row["secs"], 2),
            "max": round(row["hi"], 2), "total": round(row["total"])}


class AppSampler:
    """Uso de cada app entre duas leituras do Docker. Uma leitura simples por container, sem esperar 1 s cada."""

    def __init__(self, recorder: Recorder):
        self._recorder = recorder
        self._before: dict[str, tuple[float, dict]] = {}
        self._last = 0.0

    def sample(self, client, now: float) -> None:
        containers = [c for c in client.api.containers() if HELPER_LABEL not in (c.get("Labels") or {})]
        with ThreadPoolExecutor(max_workers=4) as pool:
            readings = list(pool.map(lambda c: self._read(client, c["Id"]), containers))
        apps: dict[str, dict[str, float]] = {}
        seen = {}
        for c, reading in zip(containers, readings):
            if reading is None:
                continue
            seen[c["Id"]] = reading
            before = self._before.get(c["Id"])
            if before:
                total = apps.setdefault(app_id(c), {})
                for metric, value in rates(before, reading).items():
                    total[metric] = total.get(metric, 0) + value
        if self._before:
            elapsed = now - self._last
            # Relógio acertado ou servidor suspenso: o intervalo não diz nada sobre o uso.
            if 0 < elapsed < 5 * APP_SAMPLE_EVERY:
                for app, values in apps.items():
                    self._recorder.add(app, values, elapsed, now)
        self._before, self._last = seen, now

    @staticmethod
    def _read(client, container_id: str) -> tuple[float, dict] | None:
        try:
            return time.monotonic(), client.api.stats(container_id, stream=False, one_shot=True)
        except (docker.errors.DockerException, OSError):
            return None  # Parou entre a lista e a leitura.


def app_id(container: dict) -> str:
    """O mesmo id que o painel usa: projeto do Compose ou nome. Cada serviço da plataforma conta sozinho."""
    project = (container.get("Labels") or {}).get(app_control.PROJECT_LABEL)
    return project if project and project != app_control.PLATFORM_PROJECT else container["Names"][0].lstrip("/")


def rates(before: tuple[float, dict], after: tuple[float, dict]) -> dict[str, float]:
    """CPU em % do servidor, memória em bytes e rede em bytes por segundo."""
    usage = app_control.usage_from_stats({**after[1], "precpu_stats": before[1].get("cpu_stats")})
    values = {"cpu": usage["cpu_percent"], "memory": usage["memory_bytes"]}
    # Na rede do host não há contador próprio: melhor não mostrar do que mostrar zero.
    if after[1].get("networks"):
        old, seconds = app_control.usage_from_stats(before[1]), max(after[0] - before[0], 0.001)
        for metric, key in (("rx", "rx_bytes"), ("tx", "tx_bytes")):
            values[metric] = max(usage[key] - old[key], 0) / seconds
    return values
