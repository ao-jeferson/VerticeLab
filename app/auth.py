"""Autenticação do VerticeLab.

- Usuários ficam em AUTH_FILE com senha em scrypt (nunca em texto puro).
- Sessões são tokens aleatórios enviados em cookie HttpOnly. Só o SHA-256 do token vai para
  SESSIONS_FILE (modo 600, no volume de dados), para a sessão sobreviver a reinícios do container.
- No primeiro start é criado o usuário padrão (jef). Ele precisa trocar a senha no primeiro login.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Optional

AUTH_FILE = Path(os.getenv("VERTICELAB_AUTH_FILE", "/var/lib/verticelab/auth.json"))
SESSIONS_FILE = Path(os.getenv("VERTICELAB_SESSIONS_FILE", "/var/lib/verticelab/sessions.json"))
SESSION_COOKIE = "vl_session"
SESSION_TTL = 12 * 3600
MIN_PASSWORD_LEN = 3
DEFAULT_USER = "jef"
# Senha inicial. Pode ser trocada por VERTICELAB_DEFAULT_PASSWORD antes do primeiro start.
DEFAULT_PASSWORD = os.getenv("VERTICELAB_DEFAULT_PASSWORD") or "vertice!0"

LOCK_WINDOW = 300
LOCK_MAX_FAILURES = 5

_lock = threading.RLock()
_sessions: dict[str, tuple[str, float]] = {}  # sha256(token) -> (usuário, expira em)
_failures: dict[str, list[float]] = {}  # ip -> instantes das falhas recentes


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    n, r, p = 2**14, 8, 1
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, dklen=64)
    return f"scrypt${n}${r}${p}${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, r, p, salt_b64, digest_b64 = stored.split("$")
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(digest_b64)
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def _read_store() -> dict:
    if not AUTH_FILE.exists():
        return {"users": {}}
    return json.loads(AUTH_FILE.read_text(encoding="utf-8"))


def _write_store(store: dict) -> None:
    AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = AUTH_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(store, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(AUTH_FILE)


def ensure_auth_store() -> None:
    """Cria o usuário padrão se o arquivo de usuários ainda não existir."""
    with _lock:
        if AUTH_FILE.exists():
            return
        _write_store({
            "users": {
                DEFAULT_USER: {
                    "password": hash_password(DEFAULT_PASSWORD),
                    "must_change_password": True,
                    "created_at": int(time.time()),
                }
            }
        })


def get_user(username: str) -> Optional[dict]:
    return _read_store()["users"].get(username)


def check_credentials(username: str, password: str) -> Optional[dict]:
    user = get_user(username)
    if not user or not verify_password(password, user["password"]):
        return None
    return {"username": username, "must_change_password": bool(user.get("must_change_password"))}


def _key(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _load_sessions() -> dict[str, tuple[str, float]]:
    """Lê as sessões salvas, descartando as expiradas ou corrompidas."""
    try:
        raw = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    now = time.time()
    loaded: dict[str, tuple[str, float]] = {}
    for key, item in raw.items() if isinstance(raw, dict) else []:
        try:
            username, expires = item
            if float(expires) > now:
                loaded[str(key)] = (str(username), float(expires))
        except (TypeError, ValueError):
            continue
    return loaded


def _save_sessions() -> None:
    """Grava as sessões de forma atômica, com permissão 600. Chamar sob _lock."""
    try:
        SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = SESSIONS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(_sessions), encoding="utf-8")
        os.chmod(tmp, 0o600)
        tmp.replace(SESSIONS_FILE)
    except OSError:
        # Sem escrita o login continua valendo em memória; só não sobrevive a reinício.
        pass


def create_session(username: str) -> str:
    token = secrets.token_urlsafe(32)
    with _lock:
        _purge_expired()
        _sessions[_key(token)] = (username, time.time() + SESSION_TTL)
        _save_sessions()
    return token


def user_from_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    with _lock:
        item = _sessions.get(_key(token))
        if not item:
            return None
        username, expires = item
        if time.time() >= expires:
            _sessions.pop(_key(token), None)
            _save_sessions()
            return None
    user = get_user(username)
    if not user:
        return None
    return {"username": username, "must_change_password": bool(user.get("must_change_password")), "token": token}


def destroy_session(token: Optional[str]) -> None:
    if token:
        with _lock:
            if _sessions.pop(_key(token), None) is not None:
                _save_sessions()


def _purge_expired() -> None:
    now = time.time()
    for key in [k for k, (_, exp) in _sessions.items() if exp <= now]:
        _sessions.pop(key, None)


def change_password(username: str, current: str, new: str, keep_token: Optional[str]) -> None:
    """Troca a senha. Levanta ValueError com mensagem para o usuário em caso de erro."""
    with _lock:
        store = _read_store()
        user = store["users"].get(username)
        if not user:
            raise ValueError("Usuário não encontrado.")
        if not verify_password(current, user["password"]):
            raise ValueError("Senha atual incorreta.")
        if len(new) < MIN_PASSWORD_LEN:
            raise ValueError(f"A nova senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres.")
        if new == current:
            raise ValueError("A nova senha precisa ser diferente da atual.")
        if new.lower() == username.lower():
            raise ValueError("A senha não pode ser igual ao usuário.")
        user["password"] = hash_password(new)
        user["must_change_password"] = False
        user["password_changed_at"] = int(time.time())
        _write_store(store)
        # Derruba as outras sessões desse usuário; a atual continua válida.
        keep_key = _key(keep_token) if keep_token else None
        for key in [k for k, (u, _) in _sessions.items() if u == username and k != keep_key]:
            _sessions.pop(key, None)
        _save_sessions()


USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,32}$")


def is_first_run() -> bool:
    """True enquanto o administrador ainda é o usuário padrão, sem conta criada pelo assistente."""
    with _lock:
        user = _read_store()["users"].get(DEFAULT_USER) or {}
        return bool(user.get("must_change_password"))


def _check_new_account(username: str, password: str) -> None:
    if not USERNAME_RE.match(username):
        raise ValueError("Usuário: de 3 a 32 caracteres, letras, números, ponto, traço ou underline.")
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"A senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres.")
    if password.lower() == username.lower():
        raise ValueError("A senha não pode ser igual ao usuário.")


def create_first_admin(username: str, password: str, language: str = "en") -> None:
    """Troca o usuário padrão pelo administrador escolhido no assistente.

    Só funciona uma vez, enquanto is_first_run() for verdadeiro. Levanta PermissionError
    se a conta já existe e ValueError com mensagem para o usuário se os dados não forem válidos.
    """
    _check_new_account(username, password)
    with _lock:
        store = _read_store()
        if not (store["users"].get(DEFAULT_USER) or {}).get("must_change_password"):
            raise PermissionError("Administrador já criado.")
        store["users"] = {
            username: {
                "password": hash_password(password),
                "role": "admin",
                "must_change_password": False,
                "created_at": int(time.time()),
                "language": check_language(language),
            }
        }
        _write_store(store)
        # Derruba as sessões do usuário padrão.
        for key in [k for k, (u, _) in _sessions.items() if u == DEFAULT_USER]:
            _sessions.pop(key, None)
        _save_sessions()


def check_language(language: str) -> str:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError("Idioma não suportado.")
    return language


def replace_first_admin(current_username: str, current: str, username: str, password: str, language: str = "") -> None:
    """Corrige o administrador ainda dentro do assistente. Pede a senha atual e derruba as sessões dele."""
    _check_new_account(username, password)
    with _lock:
        store = _read_store()
        user = store["users"].get(current_username)
        if not user or len(store["users"]) != 1:
            raise PermissionError("Administrador já criado.")
        if not verify_password(current, user["password"]):
            raise ValueError("Senha atual incorreta.")
        store["users"] = {
            username: {**user, "password": hash_password(password), "language": check_language(language) if language else user.get("language", LEGACY_LANGUAGE)}
        }
        _write_store(store)
        for key in [k for k, (u, _) in _sessions.items() if u == current_username]:
            _sessions.pop(key, None)
        _save_sessions()


def is_locked(ip: str) -> bool:
    now = time.time()
    with _lock:
        recent = [t for t in _failures.get(ip, []) if now - t < LOCK_WINDOW]
        _failures[ip] = recent
        return len(recent) >= LOCK_MAX_FAILURES


def register_failure(ip: str) -> None:
    with _lock:
        _failures.setdefault(ip, []).append(time.time())


def clear_failures(ip: str) -> None:
    with _lock:
        _failures.pop(ip, None)


# Carrega as sessões salvas ao importar o módulo (sobrevive a reinícios do container).
_sessions.update(_load_sessions())


SUPPORTED_LANGUAGES = {"en": "English", "pt-BR": "Português (Brasil)", "es": "Español"}
# Contas novas começam em inglês; contas antigas, sem o campo, continuam em português.
DEFAULT_LANGUAGE = "en"
LEGACY_LANGUAGE = "pt-BR"
ROLES = {"admin", "user"}


def user_role(user: dict) -> str:
    # Contas antigas, criadas sem papel, eram administradoras.
    return user.get("role") or "admin"


def is_main_admin(username: str) -> bool:
    """O administrador mais antigo, criado no assistente. Só a senha dele vale no Komodo e no Kopia."""
    users = _read_store()["users"]
    admins = [name for name, data in users.items() if user_role(data) == "admin"]
    return bool(admins) and username == min(admins, key=lambda name: users[name].get("created_at") or 0)


def list_users() -> list[dict]:
    with _lock:
        users = _read_store()["users"]
    return [
        {
            "username": name,
            "role": user_role(data),
            "language": data.get("language", LEGACY_LANGUAGE),
            "created_at": data.get("created_at"),
            "must_change_password": bool(data.get("must_change_password")),
        }
        for name, data in sorted(users.items())
    ]


def create_user(username: str, password: str, role: str, language: str = "en") -> None:
    if not USERNAME_RE.match(username):
        raise ValueError("Usuário: de 3 a 32 caracteres, letras, números, ponto, traço ou underline.")
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"A senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres.")
    if role not in ROLES:
        raise ValueError("Papel inválido: use admin ou user.")
    with _lock:
        store = _read_store()
        if username in store["users"]:
            raise ValueError("Já existe um usuário com este nome.")
        store["users"][username] = {
            "password": hash_password(password),
            "role": role,
            "must_change_password": False,
            "created_at": int(time.time()),
            "language": check_language(language),
        }
        _write_store(store)


def delete_user(username: str, actor: str) -> None:
    if username == actor:
        raise ValueError("Você não pode remover a própria conta.")
    with _lock:
        store = _read_store()
        target = store["users"].get(username)
        if target is None:
            raise KeyError(username)
        if user_role(target) == "admin" and sum(
            1 for u in store["users"].values() if user_role(u) == "admin"
        ) <= 1:
            raise ValueError("Não é possível remover o último administrador.")
        del store["users"][username]
        _write_store(store)
        for key in [k for k, (u, _) in _sessions.items() if u == username]:
            _sessions.pop(key, None)
        _save_sessions()


def set_language(username: str, language: str) -> None:
    check_language(language)
    with _lock:
        store = _read_store()
        if username not in store["users"]:
            raise KeyError(username)
        store["users"][username]["language"] = language
        _write_store(store)


def reset_store() -> None:
    """Volta ao estado inicial: remove todas as contas e sessões e recria o usuário padrão pendente."""
    with _lock:
        AUTH_FILE.unlink(missing_ok=True)
        _sessions.clear()
        _save_sessions()
    ensure_auth_store()


# ---------- Recuperação de senha: código de 6 dígitos com validade curta ----------

RECOVERY_TTL = 900          # 15 minutos
RECOVERY_MAX_ATTEMPTS = 5
RECOVERY_COOLDOWN = 60      # um código novo por minuto, por usuário
_recovery: dict[str, dict] = {}


def request_recovery(username: str) -> Optional[str]:
    """Gera um código para o usuário, se ele existir. Devolve o código em claro (só para envio)."""
    if get_user(username) is None:
        return None
    now = time.time()
    with _lock:
        current = _recovery.get(username)
        if current and current["expires"] - RECOVERY_TTL + RECOVERY_COOLDOWN > now:
            return None
        code = f"{secrets.randbelow(1_000_000):06d}"
        _recovery[username] = {"hash": hash_password(code), "expires": now + RECOVERY_TTL, "attempts": 0}
    return code


def confirm_recovery(username: str, code: str, new_password: str) -> None:
    if len(new_password) < MIN_PASSWORD_LEN:
        raise ValueError(f"A senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres.")
    if new_password.lower() == username.lower():
        raise ValueError("A senha não pode ser igual ao usuário.")
    with _lock:
        rec = _recovery.get(username)
        if not rec or rec["expires"] < time.time():
            _recovery.pop(username, None)
            raise ValueError("Código inválido ou expirado. Peça um novo.")
        rec["attempts"] += 1
        if rec["attempts"] > RECOVERY_MAX_ATTEMPTS:
            _recovery.pop(username, None)
            raise ValueError("Muitas tentativas. Peça um novo código.")
        if not verify_password(code.strip(), rec["hash"]):
            raise ValueError("Código inválido ou expirado. Peça um novo.")
        store = _read_store()
        if username not in store["users"]:
            raise ValueError("Código inválido ou expirado. Peça um novo.")
        store["users"][username]["password"] = hash_password(new_password)
        store["users"][username]["must_change_password"] = False
        _write_store(store)
        _recovery.pop(username, None)
        for key in [k for k, (u, _) in _sessions.items() if u == username]:
            _sessions.pop(key, None)
        _save_sessions()
