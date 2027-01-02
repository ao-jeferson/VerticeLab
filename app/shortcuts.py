"""Atalhos do Início para endereços fora deste servidor. Valem para todos os usuários do painel."""

from __future__ import annotations
import json
import os
import threading
import uuid
from pathlib import Path
from urllib.parse import urlsplit

FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "shortcuts.json"
LIMIT = 100
_lock = threading.Lock()


def read() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def _write(items: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    tmp.replace(FILE)


def clean_url(raw: str) -> str:
    """Endereço http(s) com servidor. Outros esquemas, como javascript:, rodariam dentro do painel."""
    url = raw.strip()
    if "://" not in url:
        url = f"http://{url}"
    try:
        parts = urlsplit(url)
        valid = parts.scheme in ("http", "https") and bool(parts.hostname) and (parts.port is None or parts.port > 0)
    except ValueError:
        valid = False
    if not valid or len(url) > 500 or any(c.isspace() or c in "\"'<>\\" for c in url):
        raise ValueError("Endereço inválido. Use algo como http://192.168.0.20:8080.")
    return url


def add(name: str, url: str) -> dict:
    name = " ".join(name.split())
    if not 1 <= len(name) <= 60:
        raise ValueError("O nome precisa ter de 1 a 60 caracteres.")
    item = {"id": uuid.uuid4().hex[:12], "name": name, "url": clean_url(url)}
    with _lock:
        items = read()
        if len(items) >= LIMIT:
            raise ValueError(f"O limite é de {LIMIT} atalhos.")
        _write([*items, item])
    return item


def remove(item_id: str) -> str:
    """Remove e devolve o nome. Levanta KeyError se não existir."""
    with _lock:
        items = read()
        found = next((i for i in items if i["id"] == item_id), None)
        if not found:
            raise KeyError(item_id)
        _write([i for i in items if i["id"] != item_id])
    return found["name"]
