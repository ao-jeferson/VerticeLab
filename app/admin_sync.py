"""Sincroniza a senha de admin do VerticeLab com Komodo e Kopia.

Fonte única: infra/.env (VERTICELAB_HOST_INFRA). Ao trocar a senha no VerticeLab:
- Komodo: login local com a senha atual (ou a inicial do .env, no primeiro sync),
  UpdateUserPassword com a nova e, se KOMODO_API_KEY ainda não existir no .env, cria
  uma API key do VerticeLab e grava KOMODO_API_KEY/KOMODO_API_SECRET no .env.
- Kopia: o login do servidor vai na linha de comando do container, então o container é
  recriado com a mesma configuração (lida do inspect) e a nova senha, e KOPIA_PASSWORD
  é atualizado no .env para que um `docker compose up` futuro não reverta a senha.

Falhas parciais viram avisos devolvidos a quem chamou; nunca são silenciosas.
"""

import os
from pathlib import Path

import docker
import httpx

KOMODO_API_URL = os.getenv("KOMODO_API_URL", "http://verticelab-komodo-core:9120").rstrip("/")
KOMODO_ADMIN_USER = os.getenv("KOMODO_INIT_ADMIN_USERNAME", "admin")
KOMODO_INIT_PASSWORD = os.getenv("KOMODO_INIT_ADMIN_PASSWORD", "")
KOMODO_API_KEY_NAME = "verticelab"
KOMODO_CONTAINER = os.getenv("VERTICELAB_KOMODO_CONTAINER", "verticelab-komodo-core")
KOPIA_CONTAINER = os.getenv("VERTICELAB_KOPIA_CONTAINER", "verticelab-kopia")
KOPIA_PASSWORD_FLAG = "--server-password="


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
    """API key do Komodo gravada no infra/.env pela troca de senha; vazia se não houver."""
    try:
        values = _read_env()
    except (OSError, RuntimeError):
        return "", ""
    return values.get("KOMODO_API_KEY", ""), values.get("KOMODO_API_SECRET", "")


def _komodo_login(client: httpx.Client, password: str) -> str:
    r = client.post(
        f"{KOMODO_API_URL}/auth/LoginLocalUser",
        json={"username": KOMODO_ADMIN_USER, "password": password},
    )
    if r.status_code != 200:
        raise KomodoError(f"login recusado (HTTP {r.status_code})")
    jwt = r.json().get("jwt")
    if not jwt:
        raise KomodoError("login sem token de sessão")
    return jwt


def _komodo_typed(client: httpx.Client, jwt: str, endpoint: str, type_name: str, params: dict) -> dict:
    # O JWT vai puro no header Authorization (sem "Bearer"), como o Komodo 1.19 espera.
    r = client.post(
        f"{KOMODO_API_URL}/{endpoint}",
        headers={"Authorization": jwt},
        json={"type": type_name, "params": params},
    )
    if r.status_code >= 400:
        raise KomodoError(f"{type_name} falhou (HTTP {r.status_code}) {r.text[:200]}")
    return r.json()


def create_komodo_key(client: httpx.Client, jwt: str) -> tuple[str, str]:
    """Cria a API key do VerticeLab e grava no infra/.env."""
    created = _komodo_typed(client, jwt, "user", "CreateApiKey", {"name": KOMODO_API_KEY_NAME})
    key = created.get("key") if isinstance(created, dict) else None
    secret = created.get("secret") if isinstance(created, dict) else None
    if not (key and secret):
        raise KomodoError("CreateApiKey não devolveu key e secret")
    _update_env({"KOMODO_API_KEY": key, "KOMODO_API_SECRET": secret})
    return key, secret


def _sync_komodo(current: str, new: str) -> list[str]:
    candidates = [current]
    if KOMODO_INIT_PASSWORD and KOMODO_INIT_PASSWORD != current:
        candidates.append(KOMODO_INIT_PASSWORD)

    with httpx.Client(timeout=15.0) as client:
        jwt = None
        for password in candidates:
            try:
                jwt = _komodo_login(client, password)
                break
            except KomodoError:
                continue
        if jwt is None:
            return [
                "Komodo não sincronizado: nenhuma senha conhecida fez login. "
                "Ajuste a senha do admin no Komodo manualmente."
            ]

        _komodo_typed(client, jwt, "write", "UpdateUserPassword", {"password": new})
        # Entra de novo com a senha nova para criar a API key com a sessão já atualizada.
        jwt = _komodo_login(client, new)

        key, secret = stored_komodo_credentials()
        if not (key and secret):
            create_komodo_key(client, jwt)
    return []


def _recreate_kopia(new_password: str) -> None:
    client = docker.from_env()
    old = client.containers.get(KOPIA_CONTAINER)
    attrs = old.attrs
    config = attrs["Config"]
    host = attrs["HostConfig"]

    if host.get("PortBindings"):
        raise RuntimeError("o container do Kopia publica portas; recriação automática não cobre isso")

    command = config.get("Cmd") or []
    if not any(arg.startswith(KOPIA_PASSWORD_FLAG) for arg in command):
        raise RuntimeError("comando do Kopia sem --server-password")
    command = [KOPIA_PASSWORD_FLAG + new_password if arg.startswith(KOPIA_PASSWORD_FLAG) else arg for arg in command]

    networks = list((attrs["NetworkSettings"].get("Networks") or {}).keys())
    backup_name = f"{KOPIA_CONTAINER}-anterior"

    old.stop(timeout=20)
    old.rename(backup_name)
    try:
        new = client.containers.create(
            image=config["Image"],
            command=command,
            name=KOPIA_CONTAINER,
            labels=config.get("Labels") or {},
            environment=config.get("Env") or [],
            volumes=host.get("Binds") or [],
            restart_policy=host.get("RestartPolicy") or {"Name": "unless-stopped"},
            network=networks[0] if networks else None,
        )
        for name in networks[1:]:
            client.networks.get(name).connect(new)
        new.start()
    except Exception:
        # Devolve o container antigo para não deixar o Kopia fora do ar.
        old.rename(KOPIA_CONTAINER)
        old.start()
        raise
    old.remove(force=True)


def sync_admin_password(current: str, new: str) -> list[str]:
    """Propaga a senha nova para Komodo e Kopia. Devolve avisos do que não foi sincronizado.

    Dependência ainda não instalada (o assistente sobe Komodo e Kopia só ao concluir)
    não gera aviso: ela usa as senhas geradas no infra/.env na instalação.
    """
    warnings: list[str] = []
    try:
        client = docker.from_env()
    except Exception as exc:
        return [f"Komodo e Kopia não verificados: Docker indisponível ({type(exc).__name__})."]

    def installed(name: str) -> bool:
        try:
            client.containers.get(name)
            return True
        except docker.errors.NotFound:
            return False

    if installed(KOMODO_CONTAINER):
        try:
            warnings += _sync_komodo(current, new)
        except (KomodoError, httpx.HTTPError, RuntimeError) as exc:
            warnings.append(f"Komodo não sincronizado: {exc}.")

    if installed(KOPIA_CONTAINER):
        try:
            _recreate_kopia(new)
        except Exception as exc:
            warnings.append(f"Kopia não sincronizado: {exc}.")
        else:
            try:
                _update_env({"KOPIA_PASSWORD": new})
            except (OSError, RuntimeError) as exc:
                warnings.append(f"KOPIA_PASSWORD não gravado no infra/.env: {exc}.")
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
