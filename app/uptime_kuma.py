"""Página pública de status do Uptime Kuma. Sem chave: a própria página já é pública.

O servidor lê a página (config e batimentos) e guarda por 60 segundos.
"""

from __future__ import annotations
import time
from urllib.parse import urlsplit

import httpx

FRESH = 60
TIMEOUT = 8.0
MAX_CACHED = 50
STATUS = {0: "down", 1: "up", 2: "pending", 3: "maintenance"}
_cache: dict[str, dict] = {}


class KumaError(Exception):
    """Página fora do ar ou endereço que não é de uma página de status."""


def _api_urls(page: str) -> tuple[str, str]:
    parts = urlsplit(page)
    prefix = "/status/"
    if prefix not in parts.path:
        raise KumaError("O endereço precisa ser de uma página de status, com /status/ no caminho.")
    slug = parts.path.split(prefix, 1)[1].strip("/").split("/")[0]
    if not slug:
        raise KumaError("Falta o nome da página de status no endereço.")
    base = f"{parts.scheme}://{parts.netloc}/api/status-page"
    return f"{base}/{slug}", f"{base}/heartbeat/{slug}"


async def _get_json(client: httpx.AsyncClient, url: str) -> dict:
    try:
        r = await client.get(url)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise KumaError("A página de status não respondeu. Confira o endereço e a internet do servidor.") from exc


async def _read(page: str) -> dict:
    config_url, beats_url = _api_urls(page)
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, max_redirects=3) as client:
        config = await _get_json(client, config_url)
        beats = await _get_json(client, beats_url)
    heartbeats = beats.get("heartbeatList") or {}
    uptime = beats.get("uptimeList") or {}
    monitors = []
    for group in (config.get("publicGroupList") or []):
        for m in group.get("monitorList") or []:
            key = str(m.get("id"))
            last = (heartbeats.get(key) or [None])[-1] or {}
            ratio = uptime.get(f"{key}_24")
            monitors.append({
                "name": str(m.get("name", ""))[:120],
                "status": STATUS.get(last.get("status"), "unknown"),
                "uptime": round(ratio * 100, 2) if isinstance(ratio, (int, float)) else None,
            })
    return {"title": str((config.get("config") or {}).get("title", "Status"))[:120], "monitors": monitors[:50]}


async def status(page: str) -> dict:
    hit = _cache.get(page)
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    view = await _read(page)
    if len(_cache) >= MAX_CACHED:
        _cache.pop(next(iter(_cache)))
    _cache[page] = {**view, "at": time.time()}
    return _cache[page]
