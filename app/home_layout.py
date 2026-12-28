"""Layout do Início de cada conta: grupos com nome e a ordem dos apps soltos.

Fica no volume de dados (verticelab-data), junto com os widgets, então acompanha a conta em qualquer
aparelho. Ninguém lê o layout de outra pessoa.
"""

import json
import os
import re
import threading
from pathlib import Path

FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "home-layout.json"
MAX_GROUPS = 20
MAX_APPS = 300
MAX_NAME = 40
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


def clean(order: list[str], groups: list[dict]) -> dict:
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
    return {"order": out_order, "groups": out_groups}


def read(owner: str) -> dict:
    with _lock:
        return _read().get(owner, {"order": [], "groups": []})


def save(owner: str, order: list[str], groups: list[dict]) -> dict:
    layout = clean(order, groups)
    with _lock:
        data = _read()
        _write({**data, owner: layout})
    return layout
