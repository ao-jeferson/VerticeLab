"""Layout do Início de cada conta: grupos com nome, a ordem dos apps soltos e,
desde o [C23], a grade customizável do Início (apps, widgets e pastas/grupos).

Fica no volume de dados (verticelab-data), junto com os widgets, então acompanha a conta em qualquer
aparelho. Ninguém lê o layout de outra pessoa.
"""
from __future__ import annotations


import json
import os
import re
import threading
from pathlib import Path

FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "home-layout.json"
MAX_GROUPS = 20
MAX_APPS = 300
MAX_NAME = 40
MAX_HOME_ITEMS = 400
HOME_KINDS = ("app", "widget", "group")
_lock = threading.Lock()
_ID = re.compile(r"^[a-z0-9]{6,32}$")


def _read() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _write(data: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(FILE)


def _key(value: str) -> str:
    if not value or len(value) > 200:
        raise ValueError("App inválido no layout.")
    return value


def _clean_home(home: dict | None) -> dict | None:
    """Grade do Início [C23]: itens app/widget/group, sem repetir, span 1 ou 2.

    Ausente (cliente antigo) continua ausente, para não apagar a grade de
    quem já customizou ao salvar só a ordem/grupos por outro caminho.
    """
    if home is None:
        return None
    items = home.get("items", []) if isinstance(home, dict) else None
    if not isinstance(items, list) or len(items) > MAX_HOME_ITEMS:
        raise ValueError("Layout grande demais.")
    seen, out = set(), []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Item inválido no layout do Início.")
        kind, key, span = item.get("kind"), item.get("key"), item.get("span", 1)
        if kind not in HOME_KINDS or not isinstance(key, str) or not key or len(key) > 200:
            raise ValueError("Item inválido no layout do Início.")
        if span not in (1, 2):
            raise ValueError("Item inválido no layout do Início.")
        if (kind, key) in seen:
            continue
        seen.add((kind, key))
        out.append({"kind": kind, "key": key, "span": span})
    return {"items": out}


def clean(order: list[str], groups: list[dict], home: dict | None = None) -> dict:
    """Valida o layout enviado. Um app não pode estar em dois lugares, e grupos têm nome e id próprios."""
    if len(order) > MAX_APPS or len(groups) > MAX_GROUPS:
        raise ValueError("Layout grande demais.")
    seen: set[str] = set()
    out_order = []
    for k in order:
        k = _key(k)
        if k not in seen:
            seen.add(k)
            out_order.append(k)
    out_groups, ids = [], set()
    for g in groups:
        gid, name = g.get("id", ""), " ".join(str(g.get("name", "")).split())
        if not _ID.match(gid) or gid in ids:
            raise ValueError("Grupo inválido.")
        if not name or len(name) > MAX_NAME:
            raise ValueError(f"O nome do grupo pode ter de 1 a {MAX_NAME} caracteres.")
        keys = []
        for k in g.get("keys", []):
            k = _key(k)
            if k not in seen:
                seen.add(k)
                keys.append(k)
        ids.add(gid)
        out_groups.append({"id": gid, "name": name, "keys": keys})
    if len(seen) > MAX_APPS:
        raise ValueError("Layout grande demais.")
    layout = {"order": out_order, "groups": out_groups}
    cleaned_home = _clean_home(home)
    if cleaned_home is not None:
        layout["home"] = cleaned_home
    return layout


def read(owner: str) -> dict:
    with _lock:
        return _read().get(owner, {"order": [], "groups": []})


def save(owner: str, order: list[str], groups: list[dict], home: dict | None = None) -> dict:
    layout = clean(order, groups, home)
    with _lock:
        data = _read()
        _write({**data, owner: layout})
    return layout
