"""Feed RSS, Atom ou JSON Feed, buscado pelo servidor.

O navegador nunca fala com o site do feed: o servidor busca, lê e guarda por 15 minutos.
Só http e https, com limite de tamanho e de redirecionamentos.
"""

import json
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime

import httpx

FRESH = 15 * 60
USABLE = 6 * 3600  # sem resposta do site, a última leitura ainda serve por este tempo
MAX_BYTES = 1_000_000
MAX_ITEMS = 5
MAX_CACHED = 100
ATOM = "{http://www.w3.org/2005/Atom}"
_cache: dict[str, dict] = {}


class FeedError(Exception):
    """Site fora do ar ou conteúdo que não é um feed. A mensagem vai para a pessoa."""


def _text(node, path: str) -> str:
    found = node.find(path) if node is not None else None
    return " ".join((found.text or "").split()) if found is not None and found.text else ""


def _atom_link(node) -> str:
    for link in node.findall(f"{ATOM}link"):
        if link.get("rel", "alternate") == "alternate" and link.get("href"):
            return link.get("href")
    return ""


def _when(raw: str) -> float | None:
    if not raw:
        return None
    try:
        return parsedate_to_datetime(raw).timestamp()
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _parse_xml(body: bytes) -> dict:
    root = ET.fromstring(body)
    if root.tag == f"{ATOM}feed":
        items = [{
            "title": _text(e, f"{ATOM}title") or "(sem título)",
            "link": _atom_link(e),
            "at": _when(_text(e, f"{ATOM}updated") or _text(e, f"{ATOM}published")),
        } for e in root.findall(f"{ATOM}entry")]
        return {"title": _text(root, f"{ATOM}title") or "Feed", "items": items}
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise FeedError("O endereço não tem um feed RSS ou Atom.")
    items = [{
        "title": _text(e, "title") or "(sem título)",
        "link": _text(e, "link"),
        "at": _when(_text(e, "pubDate")),
    } for e in channel.findall("item")]
    return {"title": _text(channel, "title") or "Feed", "items": items}


def _parse_json(data: dict) -> dict:
    if not isinstance(data.get("items"), list):
        raise FeedError("O endereço não tem um JSON Feed.")
    items = [{
        "title": str(i.get("title") or i.get("summary") or "(sem título)")[:300],
        "link": str(i.get("url") or i.get("external_url") or ""),
        "at": _when(str(i.get("date_published") or "")),
    } for i in data["items"] if isinstance(i, dict)]
    return {"title": str(data.get("title") or "Feed")[:200], "items": items}


def _view(body: bytes, kind: str) -> dict:
    try:
        if "json" in kind:
            view = _parse_json(json.loads(body))
        else:
            view = _parse_xml(body)
    except (ET.ParseError, ValueError, TypeError, AttributeError) as exc:
        raise FeedError("O conteúdo do endereço não é um feed válido.") from exc
    view["items"] = view["items"][:MAX_ITEMS]
    return view


async def fetch(url: str) -> tuple[bytes, str]:
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, max_redirects=3) as client:
            async with client.stream("GET", url, headers={"Accept": "application/rss+xml, application/atom+xml, application/feed+json, */*;q=0.1"}) as r:
                r.raise_for_status()
                chunks, size = [], 0
                async for chunk in r.aiter_bytes():
                    size += len(chunk)
                    if size > MAX_BYTES:
                        raise FeedError("O feed é grande demais (mais de 1 MB).")
                    chunks.append(chunk)
                return b"".join(chunks), r.headers.get("content-type", "")
    except httpx.HTTPError as exc:
        raise FeedError("O site do feed não respondeu. Confira o endereço e a internet do servidor.") from exc


async def read(url: str) -> dict:
    hit = _cache.get(url)
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    try:
        body, kind = await fetch(url)
        view = _view(body, kind)
    except FeedError:
        if hit and time.time() - hit["at"] < USABLE:
            return hit
        raise
    if len(_cache) >= MAX_CACHED:
        _cache.pop(next(iter(_cache)))
    _cache[url] = {**view, "at": time.time()}
    return _cache[url]
