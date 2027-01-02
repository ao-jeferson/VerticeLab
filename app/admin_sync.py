"""Faz o Komodo e o Kopia usarem a senha do administrador principal do VerticeLab.

O VerticeLab só conhece a senha em texto quando ela é digitada: ao criar a conta, ao trocar,
ao recuperar e a cada login. Nesses momentos sync_admin_password confere os dois painéis e
corrige o que estiver diferente, então uma falha se resolve no login seguinte.
- Komodo: o usuário passa a ser o administrador principal (o digitado no assistente), com a mesma
  senha. Quem entrou antes com `admin` é renomeado. Acesso pela API key do VerticeLab ou por uma
  senha que ainda entre.
- Kopia: lê usuário e hash bcrypt de infra/kopia/htpasswd; ao mudar, o container é recriado.

A senha nunca é gravada em texto. Falhas viram avisos devolvidos a quem chamou.
"""
from __future__ import annotations


from __future__ import annotations
import os
import secrets
import subprocess
import threading
from pathlib import Path

import bcrypt
import httpx

KOMODO_API_URL = os.getenv("KOMODO_API_URL", "http://verticelab-komodo-core:9120").rstrip("/")
# Usuário que o Komodo cria na instalação. Vira o administrador principal do VerticeLab na primeira sincronização.
KOMODO_INIT_USER = os.getenv("KOMODO_INIT_ADMIN_USERNAME", "admin")
KOMODO_API_KEY_NAME = "verticelab"
KOMODO_CONTAINER = os.getenv("VERTICELAB_KOMODO_CONTAINER", "verticelab-komodo-core")
KOPIA_CONTAINER = os.getenv("VERTICELAB_KOPIA_CONTAINER", "verticelab-kopia")
KOPIA_HTPASSWD_FLAG = "--htpasswd-file="
# Uma sincronização por vez: login e troca de senha podem chegar juntos.
sync_lock = threading.Lock()


class KomodoError(Exception):
    pass


def _env_file() -> Path:
    infra = os.getenv("VERTICELAB_HOST_INFRA", "")
    if not infra:
        raise RuntimeError("VERTICELAB_HOST_INFRA ausente: não há infra/.env para gravar")
    return Path(infra) / ".env"


def _read_env() -> dict:
    try:
        lines = _env_file().read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    values = {}
    for line in lines:
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value
    return values


def _update_env(updates: dict) -> None:
    """Troca ou acrescenta chaves no infra/.env, com escrita atômica e permissão 600."""
    path = _env_file()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    pending = dict(updates)
    out = []
    for line in lines:
        key = line.partition("=")[0].strip() if "=" in line and not line.lstrip().startswith("#") else None
        if key in pending:
            out.append(f"{key}={pending.pop(key)}")
        else:
            out.append(line)
    out += [f"{key}={value}" for key, value in pending.items()]
    tmp = path.with_suffix(".env.tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    os.replace(tmp, path)


def stored_komodo_credentials() -> tuple[str, str]:
    """API key do Komodo gravada no infra/.env pela troca de senha; sem elas, tenta o ambiente."""
    import os
    try:
        values = _read_env()
    except (OSError, RuntimeError):
        values = {}
    key = values.get("KOMODO_API_KEY") or os.environ.get("KOMODO_API_KEY", "")
    secret = values.get("KOMODO_API_SECRET") or os.environ.get("KOMODO_API_SECRET", "")
    return key, secret


def _komodo_login(client: httpx.Client, username: str, password: str) -> str:
    r = client.post(
        f"{KOMODO_API_URL}/auth/LoginLocalUser",
        json={"username": username, "password": password},
    )
    if r.status_code != 200:
        raise KomodoError(f"login recusado (HTTP {r.status_code})")
    jwt = r.json().get("jwt")
    if not jwt:
        raise KomodoError("login sem token de sessão")
    return jwt


def _jwt_headers(jwt: str) -> dict:
    # O JWT vai puro no header Authorization (sem "Bearer"), como o Komodo 1.19 espera.
    return {"Authorization": jwt}


def _komodo_typed(client: httpx.Client, headers: dict, endpoint: str, type_name: str, params: dict) -> dict:
    r = client.post(
        f"{KOMODO_API_URL}/{endpoint}",
        headers=headers,
        json={"type": type_name, "params": params},
    )
    if r.status_code >= 400:
        raise KomodoError(f"{type_name} falhou (HTTP {r.status_code}) {r.text[:200]}")
    return r.json()


def create_komodo_key(client: httpx.Client, jwt: str) -> tuple[str, str]:
    """Cria a API key do VerticeLab e grava no infra/.env."""
    created = _komodo_typed(client, _jwt_headers(jwt), "user", "CreateApiKey", {"name": KOMODO_API_KEY_NAME})
    key = created.get("key") if isinstance(created, dict) else None
    secret = created.get("secret") if isinstance(created, dict) else None
    if not (key and secret):
        raise KomodoError("CreateApiKey não devolveu key e secret")
    _update_env({"KOMODO_API_KEY": key, "KOMODO_API_SECRET": secret})
    return key, secret


def _komodo_admin_session(client: httpx.Client, username: str, passwords: list[str]) -> tuple[dict, str]:
    """Acesso como o admin do Komodo e o nome que ele tem hoje.

    Pela API key do VerticeLab, se ela for de um dos nomes conhecidos (o digitado ou o de instalação);
    senão, por uma senha que ainda entre.
    """
    known = list(dict.fromkeys([username, KOMODO_INIT_USER]))
    key, secret = stored_komodo_credentials()
    if key and secret:
        headers = {"X-API-KEY": key, "X-API-SECRET": secret}
        try:
            user = _komodo_typed(client, headers, "auth", "GetUser", {})
        except KomodoError:
            user = {}
        # UpdateUserPassword e UpdateUserUsername mexem no dono da chave: ele precisa ser o admin.
        if user.get("username") in known:
            return headers, user["username"]
    for name in known:
        for password in filter(None, passwords):
            try:
                return _jwt_headers(_komodo_login(client, name, password)), name
            except KomodoError:
                continue
    raise KomodoError("nem a API key nem as senhas conhecidas entraram; ajuste a senha do admin no próprio Komodo")


def _sync_komodo(username: str, password: str, previous: str) -> None:
    with httpx.Client(timeout=15.0) as client:
        try:
            jwt = _komodo_login(client, username, password)
        except KomodoError:
            headers, current = _komodo_admin_session(client, username, [previous, read_setting("KOMODO_INIT_ADMIN_PASSWORD")])
            if current != username:
                _komodo_typed(client, headers, "write", "UpdateUserUsername", {"username": username})
            _komodo_typed(client, headers, "write", "UpdateUserPassword", {"password": password})
            jwt = _komodo_login(client, username, password)
        if not all(stored_komodo_credentials()):
            create_komodo_key(client, jwt)


def _kopia_file() -> Path:
    return _env_file().parent / "kopia" / "htpasswd"


def _write_kopia_line(line: str) -> None:
    path = _kopia_file()
    path.parent.mkdir(mode=0o700, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(line)
    tmp.replace(path)


def _bcrypt_input(password: str) -> bytes:
    # O bcrypt usa só os primeiros 72 bytes, e a biblioteca recusa mais que isso.
    return password.encode("utf-8")[:72]


def _write_kopia_password(password: str) -> None:
    user = read_setting("KOPIA_USER") or "admin"
    _write_kopia_line(f"{user}:{bcrypt.hashpw(_bcrypt_input(password), bcrypt.gensalt()).decode()}\n")


def ensure_kopia_login() -> None:
    """O Kopia não inicia sem o htpasswd. Instalação antiga mantém a senha do infra/.env até a sincronização."""
    if not _kopia_file().exists():
        _write_kopia_password(read_setting("KOPIA_PASSWORD") or secrets.token_urlsafe(32))


def check_kopia_recreate(container) -> None:
    """Recusa recriar um Kopia que não reabriria o repositório de backup.

    Sem a senha do repositório guardada ao lado do repository.config, ele a pede no terminal
    ao iniciar e cai em sequência.
    """
    import docker
    config = "/app/config/repository.config"
    try:
        result = container.exec_run(["sh", "-c", f"test -e {config} && ! test -e {config}.kopia-password"])
    except docker.errors.APIError:
        return  # parado ou já caindo: recriar não piora
    if result.exit_code == 0:
        raise RuntimeError(
            "o repositório de backup está conectado sem a senha dele guardada, e o Kopia não voltaria. "
            "Siga \"Kopia: instalações anteriores\" em docs/GUIA_PRODUCAO.md"
        )


def _sync_kopia(password: str, container) -> None:
    """container é None quando o Kopia ainda não foi instalado: basta deixar o arquivo pronto."""
    import infra_apply  # infra_apply importa este módulo

    path = _kopia_file()
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    stored = old.strip().partition(":")[2]
    matches = bool(stored) and bcrypt.checkpw(_bcrypt_input(password), stored.encode())
    # Container criado antes do htpasswd ainda leva a senha antiga na linha de comando.
    recreate = container is not None and not (
        matches and any(arg.startswith(KOPIA_HTPASSWD_FLAG) for arg in container.attrs["Config"].get("Cmd") or [])
    )
    if recreate:
        check_kopia_recreate(container)
    if not matches:
        _write_kopia_password(password)
    if recreate:
        result = infra_apply.run_compose("up", "-d", "--force-recreate", "--no-deps", "kopia")
        if result.returncode != 0:
            # Devolve o arquivo para o próximo login perceber a diferença e tentar de novo.
            if not matches and old:
                _write_kopia_line(old)
            raise RuntimeError("não foi possível recriar o container")
    if read_setting("KOPIA_PASSWORD"):
        write_setting("KOPIA_PASSWORD", "")


def sync_admin_password(username: str, password: str, previous: str = "") -> list[str]:
    """Leva a senha do VerticeLab ao Komodo e ao Kopia. Devolve avisos do que não foi sincronizado.

    O que ainda não foi instalado não gera aviso: o login seguinte à instalação sincroniza.
    """
    import docker
    try:
        client = docker.from_env()
    except Exception as exc:
        return [f"Komodo e Kopia não verificados: Docker indisponível ({type(exc).__name__})."]

    def installed(name: str):
        try:
            return client.containers.get(name)
        except docker.errors.NotFound:
            return None

    warnings: list[str] = []
    try:
        if installed(KOMODO_CONTAINER):
            _sync_komodo(username, password, previous)
    except httpx.TransportError:
        warnings.append("Komodo não sincronizado: ele não respondeu. O próximo login no painel tenta de novo.")
    except (KomodoError, httpx.HTTPError, docker.errors.DockerException, OSError, RuntimeError) as exc:
        warnings.append(f"Komodo não sincronizado: {exc}.")
    try:
        _sync_kopia(password, installed(KOPIA_CONTAINER))
    except (docker.errors.DockerException, subprocess.SubprocessError, OSError, RuntimeError, ValueError) as exc:
        warnings.append(f"Kopia não sincronizado: {exc}.")
    return warnings


INSTALLED_AT_KEY = "VERTICELAB_INSTALLED_AT"


def read_setting(key: str) -> str:
    """Valor de uma chave do infra/.env; sem arquivo, usa o ambiente do processo."""
    try:
        value = _read_env().get(key)
    except RuntimeError:
        value = None
    return (value if value is not None else os.getenv(key, "")).strip()


def write_setting(key: str, value: str) -> None:
    """Grava a chave no infra/.env. Valor vazio remove a linha."""
    path = _env_file()
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        lines = []
    out = []
    for line in lines:
        is_key = "=" in line and not line.lstrip().startswith("#") and line.partition("=")[0].strip() == key
        if not is_key:
            out.append(line)
    if value:
        out.append(f"{key}={value}")
    tmp = path.with_suffix(".env.tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    tmp.replace(path)
