"""Médias, mínimos e picos ao longo do tempo, do servidor e de cada app.

As leituras se somam na memória em blocos de poucos minutos e vão para o disco de tempo em tempo:
uma semana de um servidor com 50 apps cabe em poucos MB (ver history.py).
"""

import threading
import time

HOST = ""  # escopo do servidor; os demais são nomes de apps
HOST_BUCKET = 300
APP_BUCKET = 900
FLUSH_EVERY = 300
# Período -> (duração, passo dos pontos do servidor, passo dos pontos dos apps)
RANGES = {"24h": (86400, HOST_BUCKET, APP_BUCKET), "7d": (7 * 86400, 3600, 3600)}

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
            pending = self._pending
            if not pending:
                return
            self._store.add_samples([(*key, *item) for key, item in pending.items()])
            self._pending = {}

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
