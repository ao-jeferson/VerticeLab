"""Autenticação do VerticeLab.

- Usuários ficam em AUTH_FILE com senha em bcrypt (nunca em texto puro).
- Sessões são tokens aleatórios enviados em cookie HttpOnly. Só o SHA-256 do token vai para
  SESSIONS_FILE (modo 600, no volume de dados), para a sessão sobreviver a reinícios do container.
- No primeiro start é criado o usuário padrão (jef). Ele precisa trocar a senha no primeiro login.
"""
from __future__ import annotations


from __future__ import annotations
import base64
import contextlib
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

import bcrypt
import totp as _totp

AUTH_FILE = Path(os.getenv("VERTICELAB_AUTH_FILE", "/var/lib/verticelab/auth.json"))
SESSIONS_FILE = Path(os.getenv("VERTICELAB_SESSIONS_FILE", "/var/lib/verticelab/sessions.json"))
PENDING_FILE = Path(os.getenv("VERTICELAB_PENDING_FILE", "/var/lib/verticelab/login_pendente.json"))
FAILURES_FILE = Path(os.getenv("VERTICELAB_FAILURES_FILE", "/var/lib/verticelab/falhas_login.json"))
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
# Falhas de login por IP ficam em FAILURES_FILE: {ip: [instantes]}. Entre processos, o limite é um só.


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def _b64_raw(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii").rstrip("=")


def authelia_scrypt_hash(password: str) -> str:
    """Hash no formato do Authelia (go-crypt), igual ao do Rust: scrypt ln=14,r=8,p=1, chave de 32 bytes,
    base64 sem preenchimento. A senha em texto nunca é guardada; só este hash vai para o auth.json."""
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"$scrypt$ln=14,r=8,p=1${_b64_raw(salt)}${_b64_raw(digest)}"


def verify_authelia_hash(password: str, stored: str) -> bool:
    """Confere uma senha contra o hash do Authelia (para teste e diagnóstico; o login usa verify_password)."""
    try:
        _, kind, params, salt_b64, digest_b64 = stored.split("$")
        if kind != "scrypt":
            return False
        values = dict(item.split("=", 1) for item in params.split(","))
        salt = base64.b64decode(salt_b64 + "=" * (-len(salt_b64) % 4))
        expected = base64.b64decode(digest_b64 + "=" * (-len(digest_b64) % 4))
        actual = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=2 ** int(values["ln"]),
            r=int(values["r"]), p=int(values["p"]), dklen=len(expected),
        )
    except (ValueError, TypeError, KeyError):
        return False
    return hmac.compare_digest(actual, expected)


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("$2"):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored.encode("utf-8"))
        except (ValueError, TypeError):
            return False
    elif stored.startswith("scrypt$"):
        try:
            import hashlib
            _, n, r, p, salt_b64, digest_b64 = stored.split("$")
            salt = base64.b64decode(salt_b64)
            expected = base64.b64decode(digest_b64)
            actual = hashlib.scrypt(
                password.encode("utf-8"), salt=salt, n=int(n), r=int(r), p=int(p), dklen=len(expected)
            )
            import hmac
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError, AttributeError):
            return False
    return False


def _read_store() -> dict:
    if not AUTH_FILE.exists():
        return {"users": {}}
    return json.loads(AUTH_FILE.read_text(encoding="utf-8"))


def _write_store(store: dict) -> None:
    try:
        AUTH_FILE.parent.mkdir(parents=True, exist_ok=True)
    except (PermissionError, OSError) as exc:
        print(f"[auth] sem acesso ao diretório {AUTH_FILE.parent}, guardando só na memória: {exc}", flush=True)
        return
    with arquivo_travado(AUTH_FILE):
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
    if not user.get("authelia_hash"):
        # Conta antiga: a senha só é conhecida agora, então o hash do Authelia nasce neste login.
        # Sem ele o plano do SSO viria sem este usuário. Falha de escrita não impede o login.
        try:
            with _lock:
                store = _read_store()
                current = store["users"].get(username)
                if current is not None and not current.get("authelia_hash") and verify_password(password, current["password"]):
                    current["authelia_hash"] = authelia_scrypt_hash(password)
                    _write_store(store)
        except OSError:
            pass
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


# Chaves de sessão que este processo já viu no arquivo. Serve para saber, ao gravar, se uma chave some do
# arquivo por obra de outro processo (logout pelo Rust) ou se é nova (criada pelo Rust e ainda não lida).
_known_sessions: set[str] = set()


LOCK_TIMEOUT = 5.0   # segundos esperando a trava de outro processo
LOCK_STALE = 30.0    # trava com mais que isso de idade foi deixada por processo morto


@contextlib.contextmanager
def arquivo_travado(caminho: Path):
    """Trava entre processos por criação exclusiva de <arquivo>.lock. Quem não consegue em LOCK_TIMEOUT
    recebe TimeoutError (um OSError: o chamador já trata). Trava velha, de processo morto, é removida."""
    trava = caminho.with_name(caminho.name + ".lock")
    trava.parent.mkdir(parents=True, exist_ok=True)
    inicio = time.time()
    while True:
        try:
            fd = os.open(trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            break
        except FileExistsError:
            try:
                if time.time() - trava.stat().st_mtime > LOCK_STALE:
                    trava.unlink(missing_ok=True)
                    continue
            except OSError:
                continue
            if time.time() - inicio > LOCK_TIMEOUT:
                raise TimeoutError(f"arquivo travado: {caminho.name}")
            time.sleep(0.01)
    try:
        os.close(fd)
        yield
    finally:
        trava.unlink(missing_ok=True)


def _save_sessions() -> None:
    """Grava as sessões de forma atômica, com permissão 600. Chamar sob _lock.

    Mescla com o arquivo antes de gravar: sessão nova de outro processo entra na memória; sessão que este
    processo já conhecia e não está mais no arquivo sai da memória (foi encerrada por outro processo).
    """
    try:
        with arquivo_travado(SESSIONS_FILE):
            disco = _load_sessions()
            for key, item in disco.items():
                if key not in _known_sessions and key not in _sessions:
                    _sessions[key] = item
            for key in list(_known_sessions):
                if key not in disco:
                    _sessions.pop(key, None)
            SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
            tmp = SESSIONS_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(_sessions), encoding="utf-8")
            os.chmod(tmp, 0o600)
            tmp.replace(SESSIONS_FILE)
            _known_sessions.clear()
            _known_sessions.update(_sessions)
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


# Login pelo Authelia (SSO). Desligado por padrão. Só vale com domínio e com o segredo que o Traefik
# acrescenta em cada pedido: sem o segredo, o cabeçalho de identidade é ignorado, porque qualquer um na
# rede consegue enviar "Remote-User" pelo IP direto.
SSO_USER_HEADER = "remote-user"
SSO_PROXY_HEADER = "x-verticelab-proxy"


def sso_user(headers, *, enabled: bool, has_domain: bool, secret: str) -> Optional[str]:
    """Usuário que o Authelia confirmou. Só devolve nome de conta que já existe no painel."""
    if not (enabled and has_domain and secret):
        return None
    given = headers.get(SSO_PROXY_HEADER, "")
    if not hmac.compare_digest(given.encode("utf-8"), secret.encode("utf-8")):
        return None
    name = headers.get(SSO_USER_HEADER, "").strip()
    if not name or get_user(name) is None:
        return None
    return name


def user_from_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    with _lock:
        item = _sessions.get(_key(token))
        if not item:
            # Sessão criada por outro processo (o Rust, em extinção do Python): lê o arquivo uma vez.
            item = _load_sessions().get(_key(token))
            if not item:
                return None
            _sessions[_key(token)] = item
            _known_sessions.add(_key(token))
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
        user["authelia_hash"] = authelia_scrypt_hash(new)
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
                "authelia_hash": authelia_scrypt_hash(password),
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
            username: {**user, "password": hash_password(password), "authelia_hash": authelia_scrypt_hash(password), "language": check_language(language) if language else user.get("language", LEGACY_LANGUAGE)}
        }
        _write_store(store)
        for key in [k for k, (u, _) in _sessions.items() if u == current_username]:
            _sessions.pop(key, None)
        _save_sessions()


def _ler_falhas() -> dict:
    if not FAILURES_FILE.exists():
        return {}
    try:
        return json.loads(FAILURES_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def _gravar_falhas(falhas: dict) -> None:
    """Chamar só com arquivo_travado(FAILURES_FILE) já aberto por quem chama."""
    FAILURES_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = FAILURES_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(falhas, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(FAILURES_FILE)


_falhas_memoria: dict[str, list[float]] = {}  # reserva se o arquivo não puder ser gravado (ex.: sem permissão)


def _edita_falhas(edita):
    """Aplica edita(dict) às falhas, sob trava do arquivo. Se o arquivo não der, aplica à memória."""
    with _lock:
        try:
            with arquivo_travado(FAILURES_FILE):
                falhas = _ler_falhas()
                resultado = edita(falhas)
                _gravar_falhas(falhas)
                return resultado
        except OSError:
            return edita(_falhas_memoria)


def _bloqueia(falhas: dict, ip: str, now: float) -> bool:
    recent = [t for t in falhas.get(ip, []) if now - t < LOCK_WINDOW]
    falhas[ip] = recent
    return len(recent) >= LOCK_MAX_FAILURES


def is_locked(ip: str) -> bool:
    """Bloqueado se o IP teve LOCK_MAX_FAILURES falhas na janela."""
    now = time.time()
    return _edita_falhas(lambda falhas: _bloqueia(falhas, ip, now))


def register_failure(ip: str) -> None:
    _edita_falhas(lambda falhas: falhas.setdefault(ip, []).append(time.time()))


def clear_failures(ip: str) -> None:
    _edita_falhas(lambda falhas: falhas.pop(ip, None))


# Carrega as sessões salvas ao importar o módulo (sobrevive a reinícios do container).
_sessions.update(_load_sessions())
_known_sessions.update(_sessions)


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


def authelia_users() -> tuple[list[tuple[str, str, bool]], list[str]]:
    """(prontos, faltando) para o plano do Authelia: prontos levam (nome, hash, é admin); faltando são
    contas sem authelia_hash, que ganham o hash no próximo login com senha ou na troca de senha."""
    with _lock:
        users = _read_store()["users"]
    ready, missing = [], []
    for name, data in sorted(users.items()):
        if data.get("authelia_hash"):
            ready.append((name, data["authelia_hash"], user_role(data) == "admin"))
        else:
            missing.append(name)
    return ready, missing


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
            "authelia_hash": authelia_scrypt_hash(password),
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
        store["users"][username]["authelia_hash"] = authelia_scrypt_hash(new_password)
        store["users"][username]["must_change_password"] = False
        _write_store(store)
        _recovery.pop(username, None)
        for key in [k for k, (u, _) in _sessions.items() if u == username]:
            _sessions.pop(key, None)
        _save_sessions()


# ---------- Segundo fator (TOTP), opcional por conta ----------
# A conta guarda "totp" só depois de confirmar o primeiro código. Antes disso, o segredo fica em
# "totp_pending". Os códigos de recuperação são guardados em hash (scrypt), uso único.
PENDING_TTL = 300  # segundos entre a senha certa e o código do app
PENDING_MAX_ATTEMPTS = 5
RECOVERY_CODES = 8
# Tokens de segundo fator pendentes ficam em PENDING_FILE, no mesmo formato que o Rust lê:
# {sha256(token): {"user", "expires", "attempts"}}. Assim o limite e a validade valem entre processos.


def totp_enabled(username: str) -> bool:
    user = get_user(username)
    return bool(user and user.get("totp"))


def totp_begin_setup(username: str) -> tuple[str, str]:
    """Gera um segredo novo, ainda não ativo. Devolve (segredo, endereço otpauth)."""
    with _lock:
        store = _read_store()
        user = store["users"].get(username)
        if user is None:
            raise KeyError(username)
        if user.get("totp"):
            raise ValueError("O segundo fator já está ativo nesta conta.")
        secret = _totp.generate_secret()
        user["totp_pending"] = secret
        _write_store(store)
    return secret, _totp.otpauth_uri(secret, username)


def totp_confirm_setup(username: str, code: str) -> list[str]:
    """Ativa o segundo fator se o código bater com o segredo pendente. Devolve os códigos de recuperação
    uma única vez; depois só o hash fica guardado."""
    with _lock:
        store = _read_store()
        user = store["users"].get(username)
        if user is None:
            raise KeyError(username)
        secret = user.get("totp_pending")
        if not secret:
            raise ValueError("Comece a configuração antes de confirmar o código.")
        counter = _totp.verify(secret, code)
        if counter is None:
            raise ValueError("Código inválido. Confira o horário do celular e tente de novo.")
        recovery = [secrets.token_hex(4) + "-" + secrets.token_hex(4) for _ in range(RECOVERY_CODES)]
        user["totp"] = {
            "secret": secret,
            "last_counter": counter,
            "recovery": [hash_password(code_) for code_ in recovery],
        }
        user.pop("totp_pending", None)
        _write_store(store)
    return recovery


def totp_disable(username: str, password: str) -> None:
    """Desativa o segundo fator. Pede a senha atual, para que uma sessão roubada não desligue a proteção."""
    with _lock:
        store = _read_store()
        user = store["users"].get(username)
        if user is None:
            raise KeyError(username)
        if not verify_password(password, user["password"]):
            raise ValueError("Senha atual incorreta.")
        user.pop("totp", None)
        user.pop("totp_pending", None)
        _write_store(store)


def check_second_factor(username: str, code: str) -> bool:
    """Aceita um código do app (uma vez só) ou um código de recuperação (uma vez só)."""
    with _lock:
        store = _read_store()
        user = store["users"].get(username)
        totp_data = (user or {}).get("totp")
        if not totp_data:
            return False
        counter = _totp.verify(totp_data["secret"], code, last_counter=int(totp_data.get("last_counter", -1)))
        if counter is not None:
            totp_data["last_counter"] = counter
            _write_store(store)
            return True
        clean = (code or "").strip().lower()
        for index, stored in enumerate(totp_data.get("recovery", [])):
            if clean and verify_password(clean, stored):
                del totp_data["recovery"][index]
                _write_store(store)
                return True
        return False


def _ler_pendentes() -> dict:
    if not PENDING_FILE.exists():
        return {}
    try:
        return json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def _gravar_pendentes(pendentes: dict) -> None:
    """Chamar só com arquivo_travado(PENDING_FILE) já aberto por quem chama."""
    PENDING_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = PENDING_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(pendentes, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(PENDING_FILE)


_pendentes_memoria: dict[str, dict] = {}  # reserva se o arquivo não puder ser gravado


def _edita_pendentes(edita):
    """Aplica edita(dict) aos pendentes, sob trava do arquivo. Se o arquivo não der, aplica à memória."""
    with _lock:
        try:
            with arquivo_travado(PENDING_FILE):
                pendentes = _ler_pendentes()
                resultado = edita(pendentes)
                _gravar_pendentes(pendentes)
                return resultado
        except OSError:
            return edita(_pendentes_memoria)


def create_pending_login(username: str) -> str:
    """Token de uma etapa, enquanto a senha já foi aceita e falta o código do app."""
    token = secrets.token_urlsafe(32)
    now = time.time()

    def grava(pendentes: dict) -> None:
        for k in [k for k, v in pendentes.items() if v["expires"] <= now]:
            pendentes.pop(k, None)
        pendentes[_key(token)] = {"user": username, "expires": now + PENDING_TTL, "attempts": 0}

    _edita_pendentes(grava)
    return token


def take_pending_login(token: Optional[str], code: str) -> Optional[str]:
    """Confere o código no token de uma etapa. Devolve o usuário se valer, e apaga o token."""
    if not token:
        return None

    def confere(pendentes: dict) -> Optional[str]:
        item = pendentes.get(_key(token))
        if not item or item["expires"] <= time.time():
            pendentes.pop(_key(token), None)
            return None
        username = item["user"]
        if check_second_factor(username, code):
            pendentes.pop(_key(token), None)
            return username
        item["attempts"] += 1
        if item["attempts"] >= PENDING_MAX_ATTEMPTS:
            pendentes.pop(_key(token), None)
        return None

    return _edita_pendentes(confere)
