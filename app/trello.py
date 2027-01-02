"""Cartões de uma lista do Trello, para o widget do Início.

A chave e o token ficam no módulo de Chaves e credenciais (nomes `trello_key` e `trello_token`).
O servidor consulta e guarda por 5 minutos: o navegador nunca fala com o Trello nem vê os dados.
"""

from __future__ import annotations
import re
import time

import httpx

import credentials

CARDS_URL = "https://api.trello.com/1/lists/{}/cards"
FRESH = 5 * 60
MAX_CACHED = 100
LIST_ID = re.compile(r"^[0-9a-f]{24}$")
KEY, TOKEN = "trello_key", "trello_token"
_cache: dict[str, dict] = {}


class TrelloError(Exception):
    """Credencial faltando, serviço fora do ar ou lista inexistente. A mensagem vai para o usuário."""


def check_list_id(raw: str) -> str:
    value = raw.strip()
    if not LIST_ID.match(value):
        raise ValueError("O ID da lista tem 24 letras e números (veja a URL do quadro no Trello).")
    return value


def _credentials() -> tuple[str, str]:
    key, token = credentials.reveal(KEY).strip(), credentials.reveal(TOKEN).strip()
    if not key or not token:
        raise TrelloError("Configure a chave e o token do Trello em Configurações > Variáveis > Chaves e credenciais.")
    return key, token


def to_data(raw: list) -> dict:
    """Os cartões da resposta do Trello, no formato do widget (até 50, com o total)."""
    return {
        "cards": [{"name": c["name"], "due": c.get("due"), "done": bool(c.get("dueComplete")), "url": c.get("url", "")} for c in raw[:50]],
        "total": len(raw),
    }


async def cards(list_id: str) -> dict:
    list_id = check_list_id(list_id)
    hit = _cache.get(list_id)
    if hit and time.time() - hit["at"] < FRESH:
        return hit["data"]
    key, token = _credentials()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(CARDS_URL.format(list_id), params={"fields": "name,due,dueComplete,url", "key": key, "token": token})
            if r.status_code in (401, 403):
                raise TrelloError("O Trello recusou a chave ou o token. Confira os dois em Chaves e credenciais.")
            if r.status_code == 404:
                raise TrelloError("Lista não encontrada no Trello.")
            r.raise_for_status()
            raw = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        if hit:
            return hit["data"]
        raise TrelloError("O Trello não respondeu. Confira a internet do servidor.") from exc
    data = to_data(raw)
    if len(_cache) >= MAX_CACHED:
        _cache.clear()
    _cache[list_id] = {"at": time.time(), "data": data}
    return data
