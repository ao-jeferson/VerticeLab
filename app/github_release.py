"""Última versão publicada de um repositório do GitHub, para o widget do Início.

O token é opcional e fica no módulo de Chaves e credenciais (`github_widget_token`). Sem ele, repositórios
públicos funcionam com o limite anônimo do GitHub. O servidor guarda por 15 minutos; o navegador nunca fala com o GitHub.
"""

from __future__ import annotations
import re
import time

import httpx

import credentials

RELEASE_URL = "https://api.github.com/repos/{}/releases/latest"
FRESH = 15 * 60
MAX_CACHED = 100
REPO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}$")
TOKEN = "github_widget_token"
_cache: dict[str, dict] = {}


class GithubError(Exception):
    """Repositório sem versão, limite atingido ou serviço fora do ar. A mensagem vai para o usuário."""


def check_repo(raw: str) -> str:
    value = raw.strip().strip("/")
    if not REPO.match(value) or value.endswith(".git"):
        raise ValueError("Use o formato dono/repositório, por exemplo: verticelab/VerticeLab.")
    return value


async def latest(repo: str) -> dict:
    repo = check_repo(repo)
    hit = _cache.get(repo)
    if hit and time.time() - hit["at"] < FRESH:
        return hit["data"]
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    token = credentials.reveal(TOKEN).strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(RELEASE_URL.format(repo), headers=headers)
            if r.status_code == 404:
                raise GithubError("O GitHub não tem versão publicada neste repositório, ou ele é privado.")
            if r.status_code in (403, 429):
                raise GithubError("O GitHub limitou as consultas agora. Tente mais tarde ou cadastre um token em Chaves e credenciais.")
            r.raise_for_status()
            raw = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        if hit:
            return hit["data"]
        raise GithubError("O GitHub não respondeu. Confira a internet do servidor.") from exc
    data = {
        "tag": raw.get("tag_name", ""),
        "name": raw.get("name") or raw.get("tag_name", ""),
        "published_at": raw.get("published_at"),
        "url": raw.get("html_url", ""),
        "prerelease": bool(raw.get("prerelease")),
    }
    if len(_cache) >= MAX_CACHED:
        _cache.clear()
    _cache[repo] = {"at": time.time(), "data": data}
    return data
