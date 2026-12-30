"""Dependências compartilhadas das rotas: sessão, administrador e registro de atividade.

Antes morava no main.py. O main reexporta estes nomes, então as rotas não mudam.
"""
import sqlite3
import time

from fastapi import HTTPException, Request

import auth as authn
import history

HISTORY = history.History(history.DB_FILE)
HOST_ACTIVITY = "servidor"  # só administradores veem, como o registro em Administração
# Também escondidos de usuário comum: trazem nomes de contas, IPs e o que foi digitado no login.
ADMIN_ACTIVITY = (HOST_ACTIVITY, "auth", "autenticação", "usuários", "setup", "configuração", "terminal", "notificações")


def _log_activity(action: str, detail: str):
    try:
        HISTORY.add_activity(action, detail)
    except sqlite3.Error as exc:
        # Disco cheio, por exemplo: a ação já aconteceu e não pode falhar por causa do registro.
        print(f"[historico] não gravou {action}: {exc}", flush=True)


def _require_session(request: Request) -> dict:
    user = authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return user


def _is_admin(request: Request) -> bool:
    actor = _require_session(request)
    return authn.user_role(authn.get_user(actor["username"]) or {}) == "admin"


def _require_admin(request: Request) -> dict:
    actor = _require_session(request)
    if not _is_admin(request):
        raise HTTPException(status_code=403, detail="Só administradores alteram isto.")
    return actor


# ---------- cache TTL (evita refazer chamadas externas e leituras caras a cada requisição) ----------
_TTL_CACHE: dict[str, tuple[float, object]] = {}


def _ttl_get(key: str, ttl: float):
    item = _TTL_CACHE.get(key)
    if item and (time.time() - item[0]) < ttl:
        return item[1]
    return None


def _is_error_payload(value) -> bool:
    return isinstance(value, dict) and bool(value.get("error"))


async def _cached_async(key: str, ttl: float, producer):
    hit = _ttl_get(key, ttl)
    if hit is not None:
        return hit
    value = await producer()
    if not _is_error_payload(value):
        _TTL_CACHE[key] = (time.time(), value)
    return value


def _cached_sync(key: str, ttl: float, producer):
    hit = _ttl_get(key, ttl)
    if hit is not None:
        return hit
    value = producer()
    if not _is_error_payload(value):
        _TTL_CACHE[key] = (time.time(), value)
    return value


def _invalidate(*keys: str) -> None:
    for key in keys:
        _TTL_CACHE.pop(key, None)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


def _confirm_admin(request: Request, password: str) -> dict:
    """Administrador que digitou a própria senha agora. Conta como login para o bloqueio de tentativas."""
    actor = _require_admin(request)
    ip = _client_ip(request)
    if authn.is_locked(ip):
        raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde 5 minutos.")
    if not authn.check_credentials(actor["username"], password):
        authn.register_failure(ip)
        raise HTTPException(status_code=403, detail="Senha incorreta.")
    authn.clear_failures(ip)
    return actor


def _widget_call(fn, *args):
    try:
        return fn(*args)
    except KeyError:
        raise HTTPException(status_code=404, detail="Este widget já foi removido.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OSError:
        raise HTTPException(status_code=507, detail="Não foi possível gravar no servidor. Confira o espaço em disco.")
