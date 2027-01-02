"""Widgets do Início: quais são, em que ordem, e o texto das notas. Uma lista por usuário.

Ficam no volume de dados (verticelab-data), então acompanham a conta em qualquer aparelho e
continuam depois de uma atualização. Ninguém lê a lista de outra pessoa, nem o administrador.
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import github_release
import trello

FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "home-widgets.json"
LIMIT = 20
MAX_NOTE = 20_000
MAX_TITLE = 60
MAX_URL = 500
MAX_TASKS = 50
MAX_QR = 300
MAX_TASK = 200
ADDRESS = re.compile(r"[A-Za-z0-9.\-]+(:\d{1,5})?")
TARGET_KINDS = ("container", "service")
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


def _url(raw: str) -> str:
    url = raw.strip()
    if len(url) > MAX_URL or not url.startswith(("http://", "https://")) or any(c.isspace() for c in url):
        raise ValueError("Informe um endereço http ou https de feed.")
    return url


def _address(raw: str) -> str:
    """host ou host:porta, sem espaços. A porta padrão do Minecraft é 25565."""
    address = raw.strip()
    if len(address) > 100 or not ADDRESS.fullmatch(address):
        raise ValueError("Informe o endereço do servidor, como mundo.exemplo.com:25565.")
    port = address.rpartition(":")[2] if ":" in address else ""
    if port and not 1 <= int(port) <= 65535:
        raise ValueError("A porta precisa estar entre 1 e 65535.")
    return address


def _place(place: dict | None) -> dict:
    if not place:
        raise ValueError("Escolha uma cidade.")
    name = " ".join(place["name"].split())[:100]
    if not name or not (-90 <= place["lat"] <= 90 and -180 <= place["lon"] <= 180):
        raise ValueError("Cidade inválida.")
    return {"name": name, "region": " ".join(place["region"].split())[:100], "lat": place["lat"], "lon": place["lon"]}


def _when(raw: str) -> str:
    """Data e hora de uma contagem regressiva, em ISO. Aceita data sozinha ou data com hora."""
    try:
        when = datetime.fromisoformat(raw.strip()[:40])
    except ValueError:
        raise ValueError("Escolha uma data válida.")
    if when.year < 2000 or when.year > 2200:
        raise ValueError("Escolha uma data entre 2000 e 2200.")
    return when.isoformat(timespec="minutes")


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
    # span 1: largura de uma coluna; 2: linha inteira. Widgets antigos, sem o campo, contam como 1.
    item = {"id": uuid.uuid4().hex[:12], "kind": kind, "span": 1}
    if kind == "weather":
        item["place"] = _place(place)
    elif kind == "notes":
        item.update(title=_title(title), text="", rev=0, updated_at=None)
    elif kind == "clock":
        pass
    elif kind == "minecraft":
        item.update(target=_address(target), title=_title(title[:MAX_TITLE]) or "Servidor Minecraft")
    elif kind == "uptime-kuma":
        item.update(url=_url(target), title=_title(title[:MAX_TITLE]) or "Status")
    elif kind == "vikunja":
        item.update(url=_url(target), title=_title(title[:MAX_TITLE]) or "Tarefas do Vikunja")
    elif kind == "qrcode":
        text = " ".join(target.split())
        if not text or len(text) > MAX_QR:
            raise ValueError(f"O QR code pode ter de 1 a {MAX_QR} caracteres.")
        item.update(text=text, title=_title(title[:MAX_TITLE]) or "QR code")
    elif kind == "rates":
        item.update(title=_title(title[:MAX_TITLE]) or "Cotações")
    elif kind == "alerts":
        item.update(title=_title(title[:MAX_TITLE]) or "Alertas recentes")
    elif kind == "image":
        item.update(url=_url(target), title=_title(title[:MAX_TITLE]) or "")
    elif kind == "pomodoro":
        item.update(title=_title(title[:MAX_TITLE]) or "Pomodoro")
    elif kind == "tasks":
        item.update(title=_title(title[:MAX_TITLE]) or "Tarefas", items=[])
    elif kind == "link":
        item.update(url=_url(target), title=_title(title[:MAX_TITLE]) or "Link")
    elif kind == "calendar":
        item.update(url=_url(target), title=_title(title[:MAX_TITLE]) or "Calendário")
    elif kind == "feed":
        item.update(url=_url(target), title=_title(title[:MAX_TITLE]) or "Feed")
    elif kind == "countdown":
        item.update(title=_title(title) or "Contagem", target=_when(target))
    elif kind == "github":
        item.update(target=github_release.check_repo(target), title=_title(title) or "Versão")
    elif kind == "trello":
        item.update(target=trello.check_list_id(target), title=_title(title) or "Trello")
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


def set_span(owner: str, widget_id: str, span: int) -> dict:
    if span not in (1, 2):
        raise ValueError("A largura pode ser 1 ou 2.")
    with _lock:
        data = _read()
        item = _find(data.get(owner, []), widget_id)
        item["span"] = span
        _write(data)
    return item


# Altura em pixels, por conta. 0 (ou ausente) = automática, a altura do conteúdo.
MIN_HEIGHT = 160
MAX_HEIGHT = 800


def set_height(owner: str, widget_id: str, height: int) -> dict:
    if height != 0 and not (MIN_HEIGHT <= height <= MAX_HEIGHT):
        raise ValueError(f"A altura pode ser automática ou entre {MIN_HEIGHT} e {MAX_HEIGHT} px.")
    with _lock:
        data = _read()
        item = _find(data.get(owner, []), widget_id)
        if height:
            item["height"] = height
        else:
            item.pop("height", None)
        _write(data)
    return item


def set_tasks(owner: str, widget_id: str, tasks: list[dict]) -> dict:
    """A lista inteira vai de uma vez: quem salva por último vence, como numa lista pessoal."""
    if len(tasks) > MAX_TASKS:
        raise ValueError(f"A lista pode ter até {MAX_TASKS} tarefas.")
    clean = []
    for t in tasks:
        text = " ".join(t["text"].split())[:MAX_TASK]
        if not text:
            continue
        clean.append({"id": t["id"][:40], "text": text, "done": bool(t["done"])})
    with _lock:
        data = _read()
        item = _find(data.get(owner, []), widget_id)
        if item["kind"] != "tasks":
            raise KeyError(widget_id)
        item["items"] = clean
        _write(data)
    return item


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
        gone = _find(data.get(owner, []), widget_id)
        data[owner].remove(gone)
        _write(data)


def remove_owner(owner: str) -> None:
    with _lock:
        data = _read()
        if data.pop(owner, None) is not None:
            _write(data)


def remove_all() -> None:
    with _lock:
        FILE.unlink(missing_ok=True)
