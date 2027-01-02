"""Prepara o Komodo para instalar os apps publicados pelo painel.

Para um deploy funcionar, o Komodo precisa de três coisas, criadas aqui quando faltam:
- uma API key do VerticeLab, gravada no infra/.env;
- o servidor (periphery) registrado;
- um Stack para cada app, com o docker-compose.yml que está no Git.

Tudo pode ser repetido: o que já existe é aproveitado. Nomes e campos da API conferidos no
cliente oficial 1.19.5 (npm komodo_client).
"""
from __future__ import annotations


from __future__ import annotations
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


NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,39}$")
ADDRESS_RE = re.compile(r"^https?://[^\s/]+(:\d{1,5})?$")


def _find_server(client: httpx.Client, ref: str) -> dict | None:
    """Servidor do Komodo pelo id ou pelo nome. None se não existe."""
    servers = _call(client, "read", "ListServers", {})
    return next((s for s in servers if ref in (s.get("id"), s.get("name"))), None)


def _server_for_stack(client: httpx.Client, ref: str) -> str:
    """Id do servidor onde o app vai rodar. Sem referência, é o deste host."""
    if not ref:
        return _ensure_server(client)
    found = _find_server(client, ref)
    if found is None:
        raise KomodoError(f"servidor {ref} não encontrado no Komodo")
    return found["id"]


def _server_stats(client: httpx.Client, server_id: str) -> dict | None:
    """Uso atual do servidor pela Komodo (GetSystemStats, só leitura). None se a leitura falhar."""
    try:
        raw = _call(client, "read", "GetSystemStats", {"server": server_id})
    except (KomodoError, httpx.HTTPError):
        return None
    if not isinstance(raw, dict):
        return None
    disks = raw.get("disks") or []
    disk_total = sum(float(d.get("total_gb") or 0) for d in disks)
    disk_used = sum(float(d.get("used_gb") or 0) for d in disks)
    mem_total = float(raw.get("mem_total_gb") or 0)
    return {
        "cpu_perc": float(raw.get("cpu_perc") or 0),
        "mem_used_gb": float(raw.get("mem_used_gb") or 0),
        "mem_total_gb": mem_total,
        "disk_used_gb": disk_used,
        "disk_total_gb": disk_total,
    }


def list_servers() -> list[dict]:
    """Servidores cadastrados no Komodo, com nome, endereço e estado. `local` marca o deste host."""
    with _lock:
        with _client(*_ensure_key()) as client:
            servers = _call(client, "read", "ListServers", {})
            stacks = _call(client, "read", "ListStacks", {})
            stats_by_server = {}
            for s_ in servers:
                if (s_.get("info") or {}).get("state") == "Ok":
                    stats_by_server[s_.get("id", "")] = _server_stats(client, s_.get("id", ""))
    apps_by_server: dict[str, list[str]] = {}
    for stack in stacks if isinstance(stacks, list) else []:
        server_id = (stack.get("info") or {}).get("server_id") or ""
        if server_id:
            apps_by_server.setdefault(server_id, []).append(stack.get("name", ""))
    out = []
    for s in servers:
        info = s.get("info") or {}
        address = (info.get("address") or "").rstrip("/")
        apps = sorted(apps_by_server.get(s.get("id", ""), []), key=str.lower)
        out.append({
            "id": s.get("id", ""),
            "name": s.get("name", ""),
            "address": address,
            "state": info.get("state", ""),
            "local": address == PERIPHERY_ADDRESS,
            "apps": apps,
            "stats": stats_by_server.get(s.get("id", "")),
        })
    return out


def servers_overview() -> list[dict]:
    """Resumo de cada servidor para a Operação, só leitura: estado, uso, apps e containers.
    Um servidor fora do ar sai com online=False e sem uso, sem derrubar os outros. Se a contagem
    de containers falhar, `containers` vem None em vez de erro."""
    servers = list_servers()
    ids = [s["id"] for s in servers if s.get("id")]
    counts: dict[str, dict] | None = {}
    if ids:
        try:
            with _lock:
                with _client(*_ensure_key()) as client:
                    items = _call(client, "read", "ListAllDockerContainers", {"servers": ids})
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                bucket = counts.setdefault(str(item.get("server_id") or ""), {"total": 0, "running": 0})
                bucket["total"] += 1
                if item.get("state") == "running":
                    bucket["running"] += 1
        except (KomodoError, httpx.HTTPError, RuntimeError):
            counts = None
    out = []
    for s in servers:
        state = s.get("state") or ""
        online = state == "Ok"
        stats = s.get("stats") if online else None
        out.append({
            "id": s["id"],
            "name": s["name"],
            "local": s["local"],
            "state": state,
            "online": online,
            "cpu_perc": stats["cpu_perc"] if stats else None,
            "mem_used_gb": stats["mem_used_gb"] if stats else None,
            "mem_total_gb": stats["mem_total_gb"] if stats else None,
            "disk_used_gb": stats["disk_used_gb"] if stats else None,
            "disk_total_gb": stats["disk_total_gb"] if stats else None,
            "address": s.get("address", ""),
            "apps": len(s.get("apps") or []),
            "containers": (counts or {}).get(s["id"], {"total": 0, "running": 0}) if counts is not None else None,
        })
    return out


def add_server(name: str, address: str) -> str:
    """Registra o periphery de outro servidor. Ele precisa usar a mesma passkey do Komodo Core.
    Devolve o id do servidor no Komodo."""
    name, address = name.strip(), address.strip().rstrip("/")
    if not NAME_RE.match(name):
        raise KomodoError("o nome aceita letras, números, espaço, ponto, traço e sublinhado, até 40 caracteres")
    if not ADDRESS_RE.match(address):
        raise KomodoError("o endereço precisa começar com http:// ou https:// e ter o IP ou domínio e a porta do periphery, por exemplo https://192.168.1.20:8120")
    with _lock:
        with _client(*_ensure_key()) as client:
            for s in _call(client, "read", "ListServers", {}):
                if s.get("name") == name:
                    raise KomodoError(f"já existe um servidor chamado {name}")
                if ((s.get("info") or {}).get("address") or "").rstrip("/") == address:
                    raise KomodoError(f"o endereço {address} já está cadastrado como {s.get('name')}")
            created = _call(client, "write", "CreateServer", {"name": name, "config": {"address": address, "enabled": True}})
    return created["_id"]["$oid"]


def remove_server(ref: str) -> None:
    """Apaga o registro de um servidor do Komodo. Recusa o deste host e servidores com apps.
    Não mexe nos containers nem nas pastas do servidor removido."""
    with _lock:
        with _client(*_ensure_key()) as client:
            server = _find_server(client, ref)
            if server is None:
                raise KomodoError(f"servidor {ref} não encontrado no Komodo")
            if (server.get("info") or {}).get("address", "").rstrip("/") == PERIPHERY_ADDRESS:
                raise KomodoError("o servidor deste host não pode ser removido por aqui")
            used = [s.get("name", "") for s in _call(client, "read", "ListStacks", {})
                    if (s.get("info") or {}).get("server_id") == server["id"]]
            if used:
                raise KomodoError(f"ainda há apps neste servidor: {', '.join(used)}. Remova-os antes")
            _call(client, "write", "DeleteServer", {"id": server["id"]})


def list_remote_containers() -> list[dict]:
    """Containers dos outros servidores cadastrados, lidos pelo periphery deles. Só leitura.
    O servidor deste host fica de fora: a lista local vem do Docker do próprio painel."""
    import multihost

    with _lock:
        with _client(*_ensure_key()) as client:
            servers = _call(client, "read", "ListServers", {})
            remote = {
                s["id"]: s.get("name", "")
                for s in servers
                if s.get("id") and (s.get("info") or {}).get("address", "").rstrip("/") != PERIPHERY_ADDRESS
            }
            if not remote:
                return []
            items = _call(client, "read", "ListAllDockerContainers", {"servers": list(remote)})
    return multihost.normalize(items, remote)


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


def ensure_stack(app_id: str, compose: str, environment: str = "", secrets: dict[str, str] | None = None,
                 server: str = "") -> None:
    """Cria o Stack do app, ou atualiza o compose dele. As variáveis só são gravadas na criação:
    depois disso valem as que a pessoa cadastrou no Komodo, menos as senhas digitadas agora na instalação.
    `server` (nome ou id no Komodo) escolhe onde o app roda; vazio é este host. Só vale na criação:
    um app já criado num servidor não muda de lugar por aqui."""
    with _lock:
        with _client(*_ensure_key()) as client:
            stack = next((s for s in _call(client, "read", "ListStacks", {}) if s.get("name") == app_id), None)
            if stack is not None and server:
                current = (stack.get("info") or {}).get("server_id")
                if current and current != _server_for_stack(client, server):
                    raise KomodoError(f"o app {app_id} já roda em outro servidor. Remova-o antes para mudar de servidor")
            if stack is None:
                config = {"server_id": _server_for_stack(client, server), "file_contents": compose}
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
