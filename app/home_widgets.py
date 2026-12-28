"""Widgets do Início: quais são, em que ordem, e o texto das notas. Uma lista por usuário.

Ficam no volume de dados (verticelab-data), então acompanham a conta em qualquer aparelho e
continuam depois de uma atualização. Ninguém lê a lista de outra pessoa, nem o administrador.
"""

import json
import os
import threading
import time
import uuid
from pathlib import Path

FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "home-widgets.json"
LIMIT = 20
MAX_NOTE = 20_000
MAX_TITLE = 60
TARGET_KINDS = ("container", "service")
MAX_MEMBERS = LIMIT
_lock = threading.Lock()


class NoteConflict(Exception):
    """A nota mudou em outro aparelho depois que este a leu."""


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


def _title(raw: str) -> str:
    title = " ".join(raw.split())
    if len(title) > MAX_TITLE:
        raise ValueError(f"O título pode ter até {MAX_TITLE} caracteres.")
    return title


def _place(place: dict | None) -> dict:
    if not place:
        raise ValueError("Escolha uma cidade.")
    name = " ".join(place["name"].split())[:100]
    if not name or not (-90 <= place["lat"] <= 90 and -180 <= place["lon"] <= 180):
        raise ValueError("Cidade inválida.")
    return {"name": name, "region": " ".join(place["region"].split())[:100], "lat": place["lat"], "lon": place["lon"]}


def _find(items: list[dict], widget_id: str) -> dict:
    """Levanta KeyError se não existir."""
    found = next((w for w in items if w["id"] == widget_id), None)
    if not found:
        raise KeyError(widget_id)
    return found


def read(owner: str) -> list[dict]:
    with _lock:
        return _read().get(owner, [])


def get(owner: str, widget_id: str) -> dict:
    return _find(read(owner), widget_id)


def add(owner: str, kind: str, title: str = "", target: str = "", place: dict | None = None) -> dict:
    item = {"id": uuid.uuid4().hex[:12], "kind": kind}
    if kind == "weather":
        item["place"] = _place(place)
    elif kind == "notes":
        item.update(title=_title(title), text="", rev=0, updated_at=None)
    elif kind == "group":
        if not title.strip():
            raise ValueError("Dê um nome ao grupo.")
        item.update(title=_title(title), members=[])
    elif kind in TARGET_KINDS and target.strip():
        item.update(target=target.strip()[:200], title=_title(title[:MAX_TITLE]) or target.strip()[:MAX_TITLE])
    else:
        raise ValueError("Widget inválido.")
    with _lock:
        data = _read()
        items = data.get(owner, [])
        # O mesmo container ou serviço não aparece duas vezes.
        same = next((w for w in items if kind in TARGET_KINDS and (w["kind"], w.get("target")) == (kind, item["target"])), None)
        if same:
            return same
        if len(items) >= LIMIT:
            raise ValueError(f"O limite é de {LIMIT} widgets.")
        _write({**data, owner: [*items, item]})
    return item


def save_note(owner: str, widget_id: str, rev: int, title: str, text: str) -> dict:
    """rev é a versão que o aparelho leu. Se já houver outra, recusa em vez de apagar o que foi escrito lá."""
    title = _title(title)
    if len(text) > MAX_NOTE:
        raise ValueError(f"A nota pode ter até {MAX_NOTE} caracteres.")
    with _lock:
        data = _read()
        item = _find(data.get(owner, []), widget_id)
        if item["kind"] != "notes":
            raise KeyError(widget_id)
        if (item["title"], item["text"]) == (title, text):
            return item
        if item["rev"] != rev:
            raise NoteConflict
        item.update(title=title, text=text, rev=rev + 1, updated_at=time.time())
        _write(data)
    return item


def set_place(owner: str, widget_id: str, place: dict) -> dict:
    place = _place(place)
    with _lock:
        data = _read()
        item = _find(data.get(owner, []), widget_id)
        if item["kind"] != "weather":
            raise KeyError(widget_id)
        item["place"] = place
        _write(data)
    return item


def set_group(owner: str, widget_id: str, group_id: str | None) -> list[dict]:
    """Põe um container ou serviço dentro de um grupo, ou tira ele do grupo (group_id None).

    Os membros ficam guardados no próprio grupo. Um container está em no máximo um grupo.
    """
    with _lock:
        data = _read()
        items = data.get(owner, [])
        item = _find(items, widget_id)
        if item["kind"] not in TARGET_KINDS:
            raise KeyError(widget_id)
        group = _find(items, group_id) if group_id else None
        if group and group["kind"] != "group":
            raise KeyError(group_id)
        for w in items:
            if w["kind"] == "group" and widget_id in w["members"]:
                w["members"].remove(widget_id)
        if group:
            if len(group["members"]) >= MAX_MEMBERS:
                raise ValueError(f"Um grupo pode ter até {MAX_MEMBERS} containers ou serviços.")
            group["members"].append(widget_id)
        _write({**data, owner: items})
    return items


def reorder(owner: str, ids: list[str]) -> list[dict]:
    """Quem não estiver em ids, por ter sido criado em outro aparelho, fica no fim."""
    rank = {widget_id: i for i, widget_id in enumerate(ids)}
    with _lock:
        data = _read()
        items = sorted(data.get(owner, []), key=lambda w: rank.get(w["id"], len(rank)))
        _write({**data, owner: items})
    return items


def remove(owner: str, widget_id: str) -> None:
    with _lock:
        data = _read()
        items = data.get(owner, [])
        gone = _find(items, widget_id)
        items.remove(gone)
        # Quem estava no grupo removido só sai da lista dele; o próprio widget continua.
        for w in items:
            if w["kind"] == "group" and widget_id in w["members"]:
                w["members"].remove(widget_id)
        _write(data)


def remove_owner(owner: str) -> None:
    with _lock:
        data = _read()
        if data.pop(owner, None) is not None:
            _write(data)


def remove_all() -> None:
    with _lock:
        FILE.unlink(missing_ok=True)
