"""Conexões com provedores de IA: cadastro, teste e estado. [IA]

Configuração sem chave em <dados>/ai-connections.json; chaves em <dados>/ai-keys.json.
Os dois arquivos ficam com permissão 600. A API nunca devolve a chave, só diz se ela existe.
O estado (ligado, indisponível, sem resposta, recusada) fica em memória. A checagem periódica
refaz o teste de cada conexão; quando ela cai, a próxima tentativa espera mais a cada falha.
"""
from __future__ import annotations


from __future__ import annotations
import json
import logging
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import ai_providers as providers
from ai_providers import ConfigError

log = logging.getLogger(__name__)

DATA_DIR = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
CONFIG_FILE = DATA_DIR / "ai-connections.json"
KEYS_FILE = DATA_DIR / "ai-keys.json"
MAX_CONNECTIONS = 8
CHECK_INTERVAL = 60  # segundos entre checagens de uma conexão ligada
RETRY_MAX = 900  # teto do intervalo de reconexão, em segundos
TICK = 15  # de quanto em quanto tempo o laço procura conexões vencidas

_lock = threading.RLock()
_status: dict[str, dict] = {}  # id -> estado, mensagem, modelos, falhas seguidas e hora da próxima checagem


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8")) or {}
    except ValueError:
        return {}


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    tmp.replace(path)


def _connections() -> list[dict]:
    return list(_read_json(CONFIG_FILE).get("connections", []))


def _save_connections(connections: list[dict]) -> None:
    _write_json(CONFIG_FILE, {"connections": connections})


def _keys() -> dict:
    return _read_json(KEYS_FILE)


def _save_keys(keys: dict) -> None:
    _write_json(KEYS_FILE, keys)


def _find(connections: list[dict], conn_id: str) -> dict:
    for conn in connections:
        if conn["id"] == conn_id:
            return conn
    raise KeyError(conn_id)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(values: dict, current: dict | None = None) -> dict:
    """Valida os campos públicos. Campos ausentes mantêm o valor atual."""
    def pick(field: str, default: str = "") -> str:
        if field in values and values[field] is not None:
            return str(values[field]).strip()
        return str(current.get(field, default)) if current else default

    name = pick("name")[:60]
    kind = pick("kind")
    model = pick("model")[:120]
    if not name:
        raise ConfigError("Dê um nome à conexão.")
    if kind not in providers.KINDS:
        raise ConfigError("Tipo inválido: use openai ou anthropic.")
    base_url = providers.normalize_base_url(kind, pick("base_url"))
    return {"name": name, "kind": kind, "base_url": base_url, "model": model}


def _require_key(kind: str, key: str) -> None:
    if kind == "anthropic" and not key:
        raise ConfigError("A API da Anthropic exige chave.")


def _public(conn: dict, keys: dict) -> dict:
    st = _status.get(conn["id"], {})
    return {
        **conn,
        "has_key": bool(keys.get(conn["id"])),
        "state": st.get("state", "nao_verificado"),
        "detail": st.get("detail", ""),
        "checked_at": st.get("checked_at"),
        "models": st.get("models", []),
    }


def public_view() -> dict:
    with _lock:
        keys = _keys()
        return {
            "connections": [_public(conn, keys) for conn in _connections()],
            "kinds": list(providers.KINDS),
            "max_connections": MAX_CONNECTIONS,
        }


def create(values: dict) -> dict:
    with _lock:
        connections = _connections()
        if len(connections) >= MAX_CONNECTIONS:
            raise ConfigError(f"Limite de {MAX_CONNECTIONS} conexões atingido.")
        clean = _clean(values)
        key = str(values.get("api_key") or "").strip()
        _require_key(clean["kind"], key)
        conn = {"id": uuid.uuid4().hex[:12], **clean}
        connections.append(conn)
        _save_connections(connections)
        if key:
            keys = _keys()
            keys[conn["id"]] = key
            _save_keys(keys)
        return _public(conn, _keys())


def update(conn_id: str, values: dict) -> dict:
    """api_key ausente ou null mantém a chave; "" remove; outro texto troca."""
    with _lock:
        connections = _connections()
        conn = _find(connections, conn_id)
        clean = _clean(values, conn)
        keys = _keys()
        if values.get("api_key") is None:
            key = keys.get(conn_id, "")
        else:
            key = str(values["api_key"]).strip()
        _require_key(clean["kind"], key)
        conn.update(clean)
        _save_connections(connections)
        if key:
            keys[conn_id] = key
        else:
            keys.pop(conn_id, None)
        _save_keys(keys)
        _status.pop(conn_id, None)  # o estado antigo não vale mais para a nova configuração
        return _public(conn, keys)


def delete(conn_id: str) -> None:
    with _lock:
        connections = _connections()
        _find(connections, conn_id)
        _save_connections([c for c in connections if c["id"] != conn_id])
        keys = _keys()
        keys.pop(conn_id, None)
        _save_keys(keys)
        _status.pop(conn_id, None)


def _delay(state: str, failures: int) -> int:
    if state == providers.LIGADO:
        return CHECK_INTERVAL
    return min(CHECK_INTERVAL * 2 ** max(failures - 1, 0), RETRY_MAX)


def check(conn_id: str) -> dict:
    """Testa a conexão agora (teste de conexão e listagem de modelos) e guarda o estado."""
    with _lock:
        conn = _find(_connections(), conn_id)
        key = _keys().get(conn_id, "")
    state, detail, models = providers.list_models(conn["kind"], conn["base_url"], key)
    with _lock:
        failures = 0 if state == providers.LIGADO else _status.get(conn_id, {}).get("failures", 0) + 1
        _status[conn_id] = {
            "state": state,
            "detail": detail,
            "checked_at": _now(),
            "models": models,
            "failures": failures,
            "next_at": time.time() + _delay(state, failures),
        }
        return _public(conn, _keys())


def check_due(now: float | None = None) -> list[str]:
    """Checa as conexões cuja hora chegou (novas, alteradas ou com a próxima tentativa vencida)."""
    now = time.time() if now is None else now
    with _lock:
        due = [c["id"] for c in _connections() if _status.get(c["id"], {}).get("next_at", 0) <= now]
    for conn_id in due:
        try:
            check(conn_id)
        except KeyError:  # removida enquanto a checagem rodava
            continue
    return due


def run_loop() -> None:
    """Laço de fundo, iniciado uma vez com o painel."""
    while True:
        time.sleep(TICK)
        try:
            check_due()
        except Exception:  # o laço não pode morrer; a falha fica no log sem a chave
            log.exception("Falha na checagem das conexões de IA")
