"""Catálogo da Loja, consumido do repositório verticelab-catalogo.

Aquele repositório lê o selfh.st todo dia e monta os composes, as imagens e os ícones. Aqui o catálogo só é
baixado, conferido e guardado. `data/catalogo.json` é a cópia que vem com o painel, para a primeira vez e sem internet.
"""
import json
import os
import re
from pathlib import Path

import httpx

import app_data

REPO = "ao-jeferson/verticelab-catalogo"
URL = f"https://raw.githubusercontent.com/{REPO}/main/catalogo.json"
FILES_URL = f"https://cdn.jsdelivr.net/gh/{REPO}@main"
SELFHST_ICONS = "https://cdn.jsdelivr.net/gh/selfhst/icons/"
BUNDLED = Path(__file__).resolve().parent / "data/catalogo.json"
SAVED = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "catalogo.json"
MAX_BYTES = 20_000_000

ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")
IMAGE_RE = re.compile(r"[a-z0-9][a-z0-9.:/_-]*:[A-Za-z0-9_][\w.-]{0,127}(@sha256:[0-9a-f]{64})?")
ICON_RE = re.compile(r"apps/[a-z0-9._-]+/icon\.(svg|png|webp)")
ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
USER_RE = re.compile(r"\d+(:\d+)?")


def _text(value, limit: int = 2000) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _defaults(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    env = [e for e in raw.get("env") or [] if isinstance(e, dict) and ENV_RE.fullmatch(str(e.get("name")))]
    out = {"env": env, "note": _text(raw.get("note")), "command": _text(raw.get("command"))}
    return {k: v for k, v in out.items() if v}


def _app(raw: dict) -> dict:
    """Só o que o painel usa, conferido: estes campos viram compose e comandos no servidor."""
    app_id = str(raw["id"])
    icon = str(raw.get("icon") or "")
    app = {
        "id": app_id,
        "name": _text(raw.get("name"), 200) or app_id,
        "icon": f"{FILES_URL}/{icon}" if ICON_RE.fullmatch(icon) else icon if icon.startswith(SELFHST_ICONS) else f"{SELFHST_ICONS}svg/{app_id}.svg",
        "description": _text(raw.get("description")) or None,
        "summary": _text(raw.get("summary")),
        "suggest": raw.get("suggest", True) is not False,
        "defaults": _defaults(raw.get("defaults")),
        "origin": _text(raw.get("origin"), 40),
        "needs": [_text(n, 40) for n in raw.get("needs") or []],
        "formats": raw.get("formats") or {},
        "variants": raw.get("variants") or {},
        "screenshots": raw.get("screenshots") or [],
    }
    image, port = str(raw.get("image") or ""), raw.get("port")
    if not IMAGE_RE.fullmatch(image):
        return app
    app |= {"image": image, "version": _text(raw.get("version"), 60)}
    if type(port) is int and 1 <= port <= 65535:
        app["port"] = port
    secure = raw.get("https_port")
    if type(secure) is int and 1 <= secure <= 65535:
        app["https_port"] = secure
    if isinstance(raw.get("volumes"), list):
        app["volumes"] = app_data.clean([str(v) for v in raw["volumes"]])
    if USER_RE.fullmatch(str(raw.get("user") or "")):
        app["user"] = raw["user"]
    if raw.get("compose") == f"apps/{app_id}/docker-compose.yml":
        app["compose_url"] = f"https://github.com/{REPO}/blob/main/apps/{app_id}/docker-compose.yml"
    return app


def parse(content: bytes) -> dict[str, dict]:
    """{id: app}, na ordem do catálogo. App com dado inválido fica de fora; arquivo inválido levanta ValueError."""
    data = json.loads(content)
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("apps"), list):
        raise ValueError("formato de catálogo desconhecido")
    apps: dict[str, dict] = {}
    for raw in data["apps"]:
        if not isinstance(raw, dict) or not ID_RE.fullmatch(str(raw.get("id"))):
            continue
        try:
            apps[raw["id"]] = _app(raw)
        except (ValueError, TypeError):
            continue
    if not apps:
        raise ValueError("catálogo vazio")
    return apps


def load() -> dict[str, dict]:
    for file in (SAVED, BUNDLED):
        try:
            return parse(file.read_bytes())
        except (OSError, ValueError):
            continue
    return {}


async def fetch(client: httpx.AsyncClient, etag: str = "") -> tuple[bytes | None, str]:
    """(conteúdo, etag). Conteúdo None quando o catálogo não mudou."""
    r = await client.get(URL, headers={"If-None-Match": etag} if etag else {})
    if r.status_code == 304:
        return None, etag
    r.raise_for_status()
    if len(r.content) > MAX_BYTES:
        raise ValueError("catálogo grande demais")
    return r.content, r.headers.get("ETag", "")


def accept(content: bytes, current: dict[str, dict]) -> dict[str, dict]:
    """Confere e guarda o catálogo novo. Um arquivo que perdeu metade dos apps parece defeito, e é recusado."""
    apps = parse(content)
    if len(apps) < len(current) / 2:
        raise ValueError(f"o catálogo novo tem só {len(apps)} apps, contra {len(current)}")
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    partial = SAVED.with_suffix(".tmp")
    partial.write_bytes(content)
    partial.replace(SAVED)
    return apps
