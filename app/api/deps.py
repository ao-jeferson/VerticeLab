"""Dependências compartilhadas das rotas: sessão, administrador e registro de atividade.

Antes morava no main.py. O main reexporta estes nomes, então as rotas não mudam.
"""
import sqlite3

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
