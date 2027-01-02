"""Catálogo da Loja, consumido do repositório verticelab-catalogo.

Aquele repositório lê o selfh.st todo dia e monta os composes, as imagens e os ícones. Aqui o catálogo só é
baixado, conferido e guardado. `data/catalogo.json` é a cópia que vem com o painel, para a primeira vez e sem internet.
"""
from __future__ import annotations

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
# Ajustes locais homologados (IA e banco obrigatório): mesclados sobre o catálogo baixado,
# para a atualização diária do verticelab-catalogo não apagar a opção. Ver docs/catalogo-ia-e-banco.md.
LOCAL = Path(__file__).resolve().parent / "data/catalogo-local.json"
SAVED = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "catalogo.json"
MAX_BYTES = 20_000_000

ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")
IMAGE_RE = re.compile(r"[a-z0-9][a-z0-9.:/_-]*:[A-Za-z0-9_][\w.-]{0,127}(@sha256:[0-9a-f]{64})?")
ICON_RE = re.compile(r"apps/[a-z0-9._-]+/icon\.(svg|png|webp)")
ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
USER_RE = re.compile(r"\d+(:\d+)?")


def _text(value, limit: int = 2000) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _env_list(raw) -> list:
    return [e for e in raw or [] if isinstance(e, dict) and ENV_RE.fullmatch(str(e.get("name")))]


def _defaults(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    out = {"env": _env_list(raw.get("env")), "note": _text(raw.get("note")), "command": _text(raw.get("command")),
           "docker_socket": raw.get("docker_socket") is True,  # o app precisa do socket do Docker
           # Banco obrigatório do app: a instalação inclui o serviço e injeta o endereço dele
           # (sem isso o app tenta localhost e falha, como o Nextcloud fazia).
           "with_postgres": raw.get("with_postgres") is True,
           "with_redis": raw.get("with_redis") is True,
           "db_env": _env_list(raw.get("db_env"))}  # variáveis do banco, com {db_host} e afins
    return {k: v for k, v in out.items() if v}


AI_KINDS = ("env", "app", "worker", "mcp", "provider")


def _ai(raw) -> dict:
    """Integração com IA do app, como homologado no catálogo. Vazio: sem integração conhecida.

    kind env: o painel injeta endpoint, chave e modelo nas variáveis do app.
    kind app/worker/mcp/provider: a tela mostra o caminho, sem injetar variável que o app ignora.
    """
    raw = raw if isinstance(raw, dict) else {}
    if raw.get("kind") not in AI_KINDS:
        return {}
    env = raw.get("env") if isinstance(raw.get("env"), dict) else {}
    names = {}
    for key in ("base_url", "api_key"):
        if ENV_RE.fullmatch(str(env.get(key) or "")):
            names[key] = env[key]
    models = [m for m in env.get("model") or [] if ENV_RE.fullmatch(str(m))]
    if models:
        names["model"] = models
    out = {"kind": raw["kind"], "env": names, "default_model": _text(raw.get("default_model"), 60) or "geral",
           "note": _text(raw.get("note")), "docs": _text(raw.get("docs"), 300)}
    return {k: v for k, v in out.items() if v}


def _local() -> dict:
    try:
        data = json.loads(LOCAL.read_bytes())
        return data.get("apps") or {} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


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
        "defaults": _defaults({**(raw.get("defaults") or {}), **((_local().get(app_id) or {}).get("defaults") or {})}
                              if isinstance(raw.get("defaults"), dict) or _local().get(app_id) else raw.get("defaults")),
        "ai": _ai((_local().get(app_id) or {}).get("ai") or raw.get("ai")),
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


def _read(content: bytes) -> dict:
    data = json.loads(content)
    if not isinstance(data, dict) or data.get("schema") != 1 or not isinstance(data.get("apps"), list):
        raise ValueError("formato de catálogo desconhecido")
    return data


def parse(content: bytes) -> dict[str, dict]:
    """{id: app}, na ordem do catálogo. Só entra app com imagem e compose pronto no verticelab-catalogo.

    App com dado inválido fica de fora; arquivo inválido levanta ValueError.
    """
    data = _read(content)
    apps: dict[str, dict] = {}
    for raw in data["apps"]:
        if not isinstance(raw, dict) or not ID_RE.fullmatch(str(raw.get("id"))):
            continue
        try:
            app = _app(raw)
        except (ValueError, TypeError):
            continue
        if app.get("image") and app.get("port") and app.get("compose_url"):
            apps[app["id"]] = app
    if not apps:
        raise ValueError("catálogo vazio")
    return apps


def icon_ids(content: bytes) -> set[str]:
    """Ícones do selfh.st, também os de apps fora da Loja: servem para os containers instalados por fora dela."""
    data = _read(content)
    names = [str(a.get("id")) for a in data["apps"] if isinstance(a, dict)]
    return {n for n in names if ID_RE.fullmatch(n)}


def load() -> tuple[dict[str, dict], set[str]]:
    """(apps, ícones) da última cópia boa."""
    for file in (SAVED, BUNDLED):
        try:
            content = file.read_bytes()
            return parse(content), icon_ids(content)
        except (OSError, ValueError):
            continue
    return {}, set()


async def fetch(client: httpx.AsyncClient, etag: str = "") -> tuple[bytes | None, str]:
    """(conteúdo, etag). Conteúdo None quando o catálogo não mudou."""
    r = await client.get(URL, headers={"If-None-Match": etag} if etag else {})
    if r.status_code == 304:
        return None, etag
    r.raise_for_status()
    if len(r.content) > MAX_BYTES:
        raise ValueError("catálogo grande demais")
    return r.content, r.headers.get("ETag", "")


def accept(content: bytes, current: dict[str, dict]) -> tuple[dict[str, dict], set[str]]:
    """Confere e guarda o catálogo novo. Um arquivo que perdeu metade dos apps parece defeito, e é recusado."""
    apps = parse(content)
    if len(apps) < len(current) / 2:
        raise ValueError(f"o catálogo novo tem só {len(apps)} apps, contra {len(current)}")
    SAVED.parent.mkdir(parents=True, exist_ok=True)
    partial = SAVED.with_suffix(".tmp")
    partial.write_bytes(content)
    partial.replace(SAVED)
    return apps, icon_ids(content)
