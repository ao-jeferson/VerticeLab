"""Descrição do que um app/container faz, de fonte real, sem inventar.

Ordem: manual (cadastrada no painel) vence, depois catálogo, depois rótulos
OCI/compose da imagem/container. Sem fonte, texto vazio e fonte vazia: a tela
mostra estado honesto e oferece cadastrar.
"""
from __future__ import annotations
import json
import os
import re
import threading
from pathlib import Path

LABEL_KEYS = (
    "org.opencontainers.image.description",
    "org.label-schema.description",
    "verticelab.description",
    "description",
)
MAX = 500
_lock = threading.Lock()


def _clean(value) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text[:MAX]


def resolve(catalog_text="", labels=None, manual="") -> dict:
    if _clean(manual):
        return {"description": _clean(manual), "description_source": "manual"}
    if _clean(catalog_text):
        return {"description": _clean(catalog_text), "description_source": "catalog"}
    labels = labels or {}
    for key in LABEL_KEYS:
        if _clean(labels.get(key)):
            return {"description": _clean(labels[key]), "description_source": "label"}
    return {"description": "", "description_source": ""}


def _file() -> Path:
    return Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "app-descriptions.json"


def load_manual() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): _clean(v) for k, v in data.items() if _clean(v)}


def save_manual(name: str, text: str) -> dict:
    """Grava (ou apaga, com texto vazio) a descrição manual de um container."""
    with _lock:
        data = load_manual()
        if _clean(text):
            data[name] = _clean(text)
        else:
            data.pop(name, None)
        path = _file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    return data
