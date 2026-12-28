"""Prepara o Komodo para instalar os apps publicados pelo painel.

Para um deploy funcionar, o Komodo precisa de três coisas, criadas aqui quando faltam:
- uma API key do VerticeLab, gravada no infra/.env;
- o servidor (periphery) registrado;
- um Stack para cada app, com o docker-compose.yml que está no Git.

Tudo pode ser repetido: o que já existe é aproveitado. Nomes e campos da API conferidos no
cliente oficial 1.19.5 (npm komodo_client).
"""

import re
import threading
import time

import httpx

import admin_sync
import app_options
from admin_sync import KomodoError

PERIPHERY_ADDRESS = "https://verticelab-komodo-periphery:8120"
SERVER_NAME = "verticelab"
# Evita criar duas chaves ou dois servidores quando duas publicações chegam juntas.
_lock = threading.Lock()


def _call(client: httpx.Client, kind: str, type_name: str, params: dict):
    r = client.post(f"{admin_sync.KOMODO_API_URL}/{kind}/{type_name}", json=params)
    if r.status_code >= 400:
        raise KomodoError(f"{type_name} falhou (HTTP {r.status_code}) {r.text[:200]}")
    return r.json()


def _key_works(key: str, secret: str) -> bool:
    if not (key and secret):
        return False
    with _client(key, secret) as client:
        r = client.post(f"{admin_sync.KOMODO_API_URL}/read/GetVersion", json={})
    return r.status_code < 400


def _client(key: str, secret: str) -> httpx.Client:
    return httpx.Client(timeout=15.0, headers={"X-API-KEY": key, "X-API-SECRET": secret})


def _ensure_key() -> tuple[str, str]:
    key, secret = admin_sync.stored_komodo_credentials()
    if _key_works(key, secret):
        return key, secret
    # Lê do arquivo: o ambiente do processo pode ser anterior ao infra/.env atual.
    password = admin_sync.read_setting("KOMODO_INIT_ADMIN_PASSWORD")
    with httpx.Client(timeout=15.0) as client:
        try:
            jwt = admin_sync._komodo_login(client, admin_sync.KOMODO_INIT_USER, password)
        except KomodoError as exc:
            raise KomodoError(
                f"não foi possível criar a API key, {exc}. Crie uma no Komodo, em Settings, "
                "e grave KOMODO_API_KEY e KOMODO_API_SECRET nas variáveis de ambiente do painel"
            ) from exc
        return admin_sync.create_komodo_key(client, jwt)


def _ensure_server(client: httpx.Client) -> str:
    """Id do servidor deste host no Komodo. Registra o periphery se ele ainda não estiver lá."""
    servers = _call(client, "read", "ListServers", {})
    for server in servers:
        if (server.get("info") or {}).get("address", "").rstrip("/") == PERIPHERY_ADDRESS:
            return server["id"]
    if len(servers) == 1:
        # Registrado à mão com outro endereço: é o servidor que a pessoa já usa.
        return servers[0]["id"]
    if servers:
        raise KomodoError(f"há {len(servers)} servidores no Komodo e nenhum usa o endereço {PERIPHERY_ADDRESS}")
    created = _call(
        client, "write", "CreateServer",
        {"name": SERVER_NAME, "config": {"address": PERIPHERY_ADDRESS, "enabled": True}},
    )
    return created["_id"]["$oid"]


def _wait_server(client: httpx.Client, server_id: str, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while True:
        status = _call(client, "read", "GetServerState", {"server": server_id}).get("status")
        if status == "Ok":
            return
        if time.monotonic() > deadline:
            raise KomodoError(f"o servidor foi registrado, mas está com o estado {status}")
        time.sleep(2)


def ensure_ready(wait: float = 30.0) -> None:
    """Deixa a API key e o servidor prontos. Levanta KomodoError ou httpx.HTTPError se não conseguir."""
    with _lock:
        with _client(*_ensure_key()) as client:
            _wait_server(client, _ensure_server(client), wait)


def ensure_stack(app_id: str, compose: str, environment: str = "", secrets: dict[str, str] | None = None) -> None:
    """Cria o Stack do app, ou atualiza o compose dele. As variáveis só são gravadas na criação:
    depois disso valem as que a pessoa cadastrou no Komodo, menos as senhas digitadas agora na instalação."""
    with _lock:
        with _client(*_ensure_key()) as client:
            stack = next((s for s in _call(client, "read", "ListStacks", {}) if s.get("name") == app_id), None)
            if stack is None:
                config = {"server_id": _ensure_server(client), "file_contents": compose}
                if secrets:
                    environment = app_options.merge_environment(environment, secrets)
                if environment.strip():
                    config["environment"] = environment
                _call(client, "write", "CreateStack", {"name": app_id, "config": config})
                return
            if secrets:
                full = _call(client, "read", "GetStack", {"stack": stack["id"]})
                current = (full.get("config") or {}).get("environment") or ""
                environment = app_options.merge_environment(current, secrets)
                _call(client, "write", "UpdateStack", {"id": stack["id"], "config": {"environment": environment}})
            info = stack.get("info") or {}
            # Stack ligado a um repositório ou a arquivos do servidor já busca o compose sozinho.
            if info.get("repo") or info.get("linked_repo") or info.get("files_on_host"):
                return
            _call(client, "write", "UpdateStack", {"id": stack["id"], "config": {"file_contents": compose}})


def stack_variables(app_id: str) -> set[str]:
    """Variáveis com valor no Stack do app. Vazio se ele ainda não existe."""
    with _lock:
        with _client(*_ensure_key()) as client:
            stack = next((s for s in _call(client, "read", "ListStacks", {}) if s.get("name") == app_id), None)
            if stack is None:
                return set()
            full = _call(client, "read", "GetStack", {"stack": stack["id"]})
            return app_options.filled_names((full.get("config") or {}).get("environment") or "")


def interrupted_by_prune(update: dict) -> bool:
    """O deploy falhou porque uma imagem foi limpa durante o download.

    O Komodo roda `docker image prune -a -f` uma vez por dia (auto_prune, ligado por padrão). Repetir resolve.
    """
    if update.get("success") or not (update.get("target") or {}).get("id"):
        return False
    text = "\n".join((log.get("stderr") or "") for log in update.get("logs") or [] if not log.get("success"))
    return re.search(r"lease\b.*does not exist", text, re.S) is not None


def failure_reason(update: dict) -> str:
    """Resumo do erro de um deploy: a etapa que falhou e o fim da saída dela."""
    failed = next((log for log in update.get("logs") or [] if not log.get("success")), None)
    if failed is None:
        return "o Komodo não informou o motivo"
    text = re.sub(r"\x1b\[[0-9;]*m|<[^>]+>", "", failed.get("stderr") or failed.get("stdout") or "").strip()
    return f"{failed.get('stage') or 'deploy'}: {text[-400:]}" if text else f"falha em {failed.get('stage') or 'deploy'}"


def remove_stack(app_id: str, seconds: float = 90.0) -> None:
    """Para os containers do app e apaga o Stack. Volumes e pastas do servidor não são tocados."""
    with _lock:
        with _client(*_ensure_key()) as client:
            stack = next((s for s in _call(client, "read", "ListStacks", {}) if s.get("name") == app_id), None)
            if stack is None:
                return
            update = _call(client, "execute", "DestroyStack", {"stack": stack["id"]})
            update_id = (update.get("_id") or {}).get("$oid")
            deadline = time.monotonic() + seconds
            while update_id and update.get("status") != "Complete":
                if time.monotonic() > deadline:
                    raise KomodoError("os containers ainda não pararam. Tente de novo em instantes")
                time.sleep(1)
                update = _call(client, "read", "GetUpdate", {"id": update_id})
            if not update.get("success"):
                raise KomodoError(failure_reason(update))
            _call(client, "write", "DeleteStack", {"id": stack["id"]})
