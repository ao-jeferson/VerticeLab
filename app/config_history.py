"""Histórico imutável do infra/.env: cada alteração vira uma versão, e voltar/avançar só move o ponteiro.

Cada versão é um arquivo completo e nunca é editado depois de gravado. Ao alterar a configuração
estando numa versão antiga, as versões posteriores são descartadas (como um commit novo sobre um antigo).
Os arquivos contêm segredos, por isso ficam em DATA_DIR com permissão 600.
"""
from __future__ import annotations

import json
import os
import time
import uuid
from pathlib import Path

import admin_sync

DATA_DIR = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
HISTORY_DIR = DATA_DIR / "env-history"
INDEX_FILE = HISTORY_DIR / "index.json"


def _load() -> dict:
    try:
        return json.loads(INDEX_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {"versions": [], "current": None}


def _save(index: dict) -> None:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    tmp = INDEX_FILE.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, indent=2)
    tmp.replace(INDEX_FILE)


def _read_current_env() -> str:
    try:
        return admin_sync._env_file().read_text(encoding="utf-8")
    except (FileNotFoundError, RuntimeError):
        return ""


def _write_env(content: str) -> None:
    path = admin_sync._env_file()
    tmp = path.with_suffix(".env.tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    tmp.replace(path)


def _version_file(version_id: str) -> Path:
    return HISTORY_DIR / f"{version_id}.env"


def before_change(actor: str) -> None:
    """Garante que o estado atual é a primeira versão antes de qualquer alteração."""
    index = _load()
    if index["versions"]:
        return
    content = _read_current_env()
    if not content:
        return
    version_id = uuid.uuid4().hex[:12]
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(_version_file(version_id), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    index["versions"].append({"id": version_id, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "actor": actor, "note": "Valores de instalação"})
    index["current"] = version_id
    _save(index)


def record_change(actor: str, note: str) -> None:
    """Grava a versão nova depois de uma alteração; descarta versões posteriores à atual."""
    content = _read_current_env()
    index = _load()
    cur = index["current"]
    if cur:
        pos = next((i for i, v in enumerate(index["versions"]) if v["id"] == cur), len(index["versions"]) - 1)
        index["versions"] = index["versions"][: pos + 1]
        if _version_file(cur).read_text(encoding="utf-8") == content:
            return
    version_id = uuid.uuid4().hex[:12]
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    fd = os.open(_version_file(version_id), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(content)
    index["versions"].append({"id": version_id, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "actor": actor, "note": note})
    index["current"] = version_id
    _save(index)


def view() -> dict:
    index = _load()
    versions = index["versions"]
    pos = next((i for i, v in enumerate(versions) if v["id"] == index["current"]), -1)
    return {
        "versions": [
            {**{k: v[k] for k in ("id", "at", "actor", "note")}, "current": v["id"] == index["current"]}
            for v in reversed(versions)
        ],
        "can_back": pos > 0,
        "can_forward": 0 <= pos < len(versions) - 1,
    }


def move(direction: str) -> dict:
    """Volta (back) ou avança (forward) uma versão e grava o arquivo correspondente no infra/.env."""
    index = _load()
    versions = index["versions"]
    pos = next((i for i, v in enumerate(versions) if v["id"] == index["current"]), -1)
    target = pos - 1 if direction == "back" else pos + 1
    if pos < 0 or target < 0 or target >= len(versions):
        raise ValueError("Não há versão para este lado.")
    target_id = versions[target]["id"]
    _write_env(_version_file(target_id).read_text(encoding="utf-8"))
    index["current"] = target_id
    _save(index)
    return versions[target]


def _parse(text: str) -> dict:
    values = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value
    return values


def compare(a: str, b: str) -> list[dict]:
    """Diferenças entre duas versões: [{key, before, after}]. None quando a variável não existe na versão.

    Só lê versões que estão no índice, para que o id vindo da API nunca vire um caminho de arquivo.
    Os valores saem crus; quem chama decide o que mostrar (segredos ficam fora da tela).
    """
    index = _load()
    known = {v["id"] for v in index["versions"]}
    for version_id in (a, b):
        if version_id not in known:
            raise ValueError("Versão não encontrada.")
    left = _parse(_version_file(a).read_text(encoding="utf-8"))
    right = _parse(_version_file(b).read_text(encoding="utf-8"))
    return [
        {"key": key, "before": left.get(key), "after": right.get(key)}
        for key in sorted(set(left) | set(right))
        if left.get(key) != right.get(key)
    ]
