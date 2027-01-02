"""Imagens de papel de parede enviadas pelos usuários.

Ficam no volume de dados (verticelab-data), fora da imagem do painel, e por isso
continuam depois de uma atualização. Cada usuário só vê e remove as próprias.
"""

from __future__ import annotations
import json
import os
import re
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

DIR = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "wallpapers"
MAX_BYTES = 8 * 1024 * 1024
MAX_PER_USER = 20
MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
_lock = threading.Lock()


class WallpaperError(Exception):
    """Envio recusado. A mensagem vai para o usuário."""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def sniff(data: bytes) -> Optional[str]:
    """Tipo pelo conteúdo, não pelo nome. SVG fica de fora porque pode conter script."""
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _index() -> dict:
    path = DIR / "index.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _save_index(index: dict) -> None:
    _write(DIR / "index.json", json.dumps(index, indent=2).encode("utf-8"))


def _view(key: str, item: dict) -> dict:
    return {"id": key, "name": item["name"], "size": item["size"], "url": f"/api/wallpapers/{key}"}


def list_for(owner: str) -> list[dict]:
    with _lock:
        items = [(k, v) for k, v in _index().items() if v["owner"] == owner]
    return [_view(k, v) for k, v in sorted(items, key=lambda i: i[1]["created_at"], reverse=True)]


def add(owner: str, name: str, data: bytes) -> dict:
    if len(data) > MAX_BYTES:
        raise WallpaperError(f"Imagem maior que {MAX_BYTES // 1024 // 1024} MB.", 413)
    ext = sniff(data)
    if not ext:
        raise WallpaperError("Formato não aceito. Use JPG, PNG ou WebP.", 415)
    clean = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()[:60] or "Imagem enviada"
    with _lock:
        index = _index()
        if sum(1 for v in index.values() if v["owner"] == owner) >= MAX_PER_USER:
            raise WallpaperError(f"Limite de {MAX_PER_USER} imagens atingido. Remova uma para enviar outra.", 409)
        DIR.mkdir(parents=True, exist_ok=True)
        key = uuid.uuid4().hex
        _write(DIR / f"{key}.{ext}", data)
        index[key] = {"owner": owner, "name": clean, "ext": ext, "size": len(data), "created_at": time.time()}
        _save_index(index)
    return _view(key, index[key])


def find(owner: str, key: str) -> Optional[tuple[Path, str]]:
    """Arquivo e tipo da imagem, só para o dono."""
    with _lock:
        item = _index().get(key)
    if not item or item["owner"] != owner:
        return None
    path = DIR / f"{key}.{item['ext']}"
    return (path, MEDIA_TYPES[item["ext"]]) if path.is_file() else None


def remove(owner: str, key: Optional[str] = None) -> int:
    """Remove uma imagem do usuário ou, sem `key`, todas as dele."""
    return _drop(lambda k, v: v["owner"] == owner and key in (None, k))


def remove_all() -> int:
    return _drop(lambda k, v: True)


def _drop(match) -> int:
    with _lock:
        index = _index()
        gone = [k for k, v in index.items() if match(k, v)]
        for k in gone:
            (DIR / f"{k}.{index.pop(k)['ext']}").unlink(missing_ok=True)
        if gone:
            _save_index(index)
    return len(gone)
