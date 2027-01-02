"""Tarefas abertas de um projeto do Vikunja, para o widget do Início.

O endereço do widget é do projeto (https://servidor/projects/ID). O token fica no módulo de
Chaves e credenciais, com o nome `vikunja_token`. O servidor consulta e guarda por 5 minutos;
o navegador nunca fala com o Vikunja.
"""
from __future__ import annotations


from __future__ import annotations
import re
import time
from urllib.parse import urlsplit

import httpx

import credentials

FRESH = 5 * 60
MAX_CACHED = 50
MAX_TASKS = 10
TOKEN = "vikunja_token"
PROJECT = re.compile(r"/projects/(\d+)")
_cache: dict[str, dict] = {}


class VikunjaError(Exception):
    """Token faltando, endereço errado ou serviço fora do ar. A mensagem vai para a pessoa."""


def parse_project(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    found = PROJECT.search(parts.path)
    if parts.scheme not in ("http", "https") or not found:
        raise VikunjaError("Informe o endereço de um projeto do Vikunja, como https://servidor/projects/3.")
    return f"{parts.scheme}://{parts.netloc}", found.group(1)


def _token() -> str:
    token = credentials.reveal(TOKEN).strip()
    if not token:
        raise VikunjaError("Configure o token do Vikunja em Configurações > Variáveis > Chaves e credenciais, com o nome vikunja_token.")
    return token


def _due(value) -> str | None:
    """O Vikunja manda 0001-01-01 para tarefa sem prazo."""
    text = str(value or "")
    return None if not text or text.startswith("0001") else text[:10]


async def tasks(url: str) -> dict:
    base, project = parse_project(url)
    hit = _cache.get(url)
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    token = _token()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(f"{base}/api/v1/projects/{project}/tasks",
                                 params={"filter": "done = false", "per_page": MAX_TASKS},
                                 headers={"Authorization": f"Bearer {token}"})
            if r.status_code in (401, 403):
                raise VikunjaError("O Vikunja recusou o token. Confira o vikunja_token em Chaves e credenciais.")
            if r.status_code == 404:
                raise VikunjaError("Projeto não encontrado no Vikunja.")
            r.raise_for_status()
            raw = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        if hit:
            return hit
        raise VikunjaError("O Vikunja não respondeu. Confira a internet do servidor.") from exc
    view = {"tasks": [{
        "title": str(t.get("title", ""))[:200],
        "due": _due(t.get("due_date")),
        "link": f"{base}/tasks/{t.get('id')}",
    } for t in raw[:MAX_TASKS]]}
    if len(_cache) >= MAX_CACHED:
        _cache.pop(next(iter(_cache)))
    _cache[url] = {**view, "at": time.time()}
    return _cache[url]
