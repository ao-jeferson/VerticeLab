"""Opções de instalação de um app: viram linhas do docker-compose.yml e podem ser lidas de volta dele."""
from __future__ import annotations
import json
import re
import shlex
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field

import app_data

ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,99}")
HOST_PATH_RE = re.compile(r"/[^:\x00-\x1f]*")
DEVICE_RE = re.compile(r"/dev/[A-Za-z0-9._/-]+")
RESTART = ("unless-stopped", "always", "on-failure", "no")
# O padrão do Docker é 1024: só pesa quando a CPU está disputada.
CPU_SHARES = {"low": 256, "normal": 1024, "high": 2048}
CAPABILITIES = (
    "AUDIT_CONTROL", "AUDIT_READ", "BLOCK_SUSPEND", "BPF", "CHECKPOINT_RESTORE", "DAC_READ_SEARCH", "IPC_LOCK",
    "IPC_OWNER", "LEASE", "LINUX_IMMUTABLE", "MAC_ADMIN", "MAC_OVERRIDE", "NET_ADMIN", "NET_BROADCAST", "PERFMON",
    "SYS_ADMIN", "SYS_BOOT", "SYS_MODULE", "SYS_NICE", "SYS_PACCT", "SYS_PTRACE", "SYS_RAWIO", "SYS_RESOURCE",
    "SYS_TIME", "SYS_TTY_CONFIG", "SYSLOG", "WAKE_ALARM",
)


class EnvVar(BaseModel):
    name: str
    value: str = ""
    secret: bool = False  # o valor vai só para o Komodo; no compose fica ${NOME}
    # Nome da variável secreta no Komodo quando difere do nome no app
    # (ex.: PAPERLESS_DBPASS lê a mesma senha de PAPERLESS_NGX_DB_PASSWORD).
    secret_ref: str = ""


class Port(BaseModel):
    host: int = Field(ge=1, le=65535)
    container: int = Field(ge=1, le=65535)
    protocol: Literal["tcp", "udp"] = "tcp"
    ip: str = Field(default="", pattern=r"^(\d{1,3}(\.\d{1,3}){3})?$")  # só de compose editado à mão: porta presa a um IP


class HostFolder(BaseModel):
    host: str
    container: str
    read_only: bool = False


class Device(BaseModel):
    host: str
    container: str = ""


class Options(BaseModel):
    env: list[EnvVar] = []
    # "panel": a senha do VerticeLab também entra no app (só apps em app_login.LOGIN_VARS). "own": login próprio do app.
    login_mode: Literal["panel", "own"] = "own"
    host_port: Optional[int] = Field(default=None, ge=1, le=65535)  # sem domínio; None escolhe uma livre
    ports: list[Port] = []  # além da porta principal
    host_folders: list[HostFolder] = []
    # "proxy": só a rede do Traefik. "host": rede do servidor. Outro nome: uma rede Docker que já existe no servidor, além da proxy.
    network: str = Field(default="proxy", pattern=r"^(proxy|host|[A-Za-z0-9][A-Za-z0-9_.-]{0,63})$")
    restart: Literal["unless-stopped", "always", "on-failure", "no"] = "unless-stopped"
    memory_mb: Optional[int] = Field(default=None, ge=16, le=4_194_304)
    cpu: Literal["low", "normal", "high"] = "normal"
    command: str = ""
    devices: list[Device] = []
    capabilities: list[str] = []
    privileged: bool = False
    # Socket do Docker (/var/run/docker.sock): dá controle total do servidor. Só quando o app pede.
    docker_socket: bool = False


def _path(path: str) -> str:
    return path.strip().rstrip("/") or "/"


def check(opts: Options) -> None:
    """Levanta ValueError, com o motivo, se alguma opção não puder ir para o compose."""
    names = [e.name.strip() for e in opts.env]
    for env, name in zip(opts.env, names):
        if not ENV_RE.fullmatch(name):
            raise ValueError(f"Nome de variável inválido: {name or 'em branco'}")
        if names.count(name) > 1:
            raise ValueError(f"A variável {name} aparece mais de uma vez")
        if re.search(r"[\x00-\x1f]", env.value):
            raise ValueError(f"A variável {name} precisa caber em uma linha")
        # O Komodo corta o valor em " #", troca [[...]] e o valor segue entre aspas simples no .env.
        if env.secret and ("'" in env.value or " #" in env.value or "[[" in env.value):
            raise ValueError(f"A senha em {name} não pode ter aspas simples, espaço seguido de # nem [[")
    hosts = [(p.host, p.protocol) for p in opts.ports] + ([(opts.host_port, "tcp")] if opts.host_port else [])
    for port, protocol in hosts:
        if hosts.count((port, protocol)) > 1:
            raise ValueError(f"A porta {port}/{protocol} do servidor aparece mais de uma vez")
    for folder in opts.host_folders:
        if not HOST_PATH_RE.fullmatch(folder.host.strip()) or ".." in folder.host.split("/"):
            raise ValueError(f"Pasta do servidor inválida: {folder.host.strip() or 'em branco'}. Use o caminho completo, começando com /")
        if not HOST_PATH_RE.fullmatch(folder.container.strip()) or ".." in folder.container.split("/") or _path(folder.container) == "/":
            raise ValueError(f"Pasta do container inválida: {folder.container.strip() or 'em branco'}")
    targets = [_path(f.container) for f in opts.host_folders]
    if len(set(targets)) < len(targets):
        raise ValueError("Duas pastas do servidor apontam para a mesma pasta do container")
    if opts.docker_socket and DOCKER_SOCKET in targets:
        raise ValueError(f"A pasta {DOCKER_SOCKET} já é o socket do Docker: use a opção de socket, não uma pasta")
    for device in opts.devices:
        for path in filter(None, (device.host.strip(), device.container.strip())):
            if not DEVICE_RE.fullmatch(path) or ".." in path.split("/"):
                raise ValueError(f"Dispositivo inválido: {path}. Use um caminho de /dev")
        if not device.host.strip():
            raise ValueError("Dispositivo em branco")
    for cap in opts.capabilities:
        if cap not in CAPABILITIES:
            raise ValueError(f"Permissão desconhecida: {cap}")
    if re.search(r"[\x00-\x1f]", opts.command):
        raise ValueError("O comando precisa caber em uma linha")
    try:
        shlex.split(opts.command)
    except ValueError:
        raise ValueError("Comando com aspas sem fechar") from None
    if opts.network == "host" and opts.ports:
        raise ValueError("Na rede do servidor o app já usa as portas direto: remova as portas adicionais")
    if opts.network == "none":
        raise ValueError("Sem rede o Traefik não alcança o app: escolha outra rede, ou só a proxy")


def extra_network(opts: Options) -> str:
    """Rede Docker existente, além da proxy, em que o app também entra. Vazio se não tiver."""
    return "" if opts.network in ("proxy", "host") else opts.network


def _q(text: str) -> str:
    """Texto entre aspas no YAML, sem que o Compose troque $ por variável."""
    return json.dumps(text.replace("$", "$$"), ensure_ascii=False)


def env_lines(opts: Options) -> str:
    if not opts.env:
        return ""
    rows = []
    for env in opts.env:
        name = env.name.strip()
        ref = env.secret_ref.strip() or name
        value = f'"${{{ref}:?defina {ref} no Komodo}}"' if env.secret else _q(env.value)
        rows.append(f"      {name}: {value}\n")
    return "    environment:\n" + "".join(rows)


DOCKER_SOCKET = "/var/run/docker.sock"


def folder_lines(opts: Options) -> str:
    lines = "".join(
        f"      - {_q(_path(f.host) + ':' + _path(f.container) + (':ro' if f.read_only else ''))}\n" for f in opts.host_folders
    )
    if opts.docker_socket:
        lines += f"      - {_q(DOCKER_SOCKET + ':' + DOCKER_SOCKET)}\n"
    return lines


def port_lines(opts: Options) -> str:
    return "".join(f'      - "{p.ip + ":" if p.ip else ""}{p.host}:{p.container}{"/udp" if p.protocol == "udp" else ""}"\n' for p in opts.ports)


def extra_lines(opts: Options) -> str:
    """Opções avançadas do serviço principal; as que estão no padrão não aparecem."""
    out = ""
    if opts.command.strip():
        out += f"    command: [{', '.join(_q(a) for a in shlex.split(opts.command))}]\n"
    if opts.memory_mb:
        out += f"    mem_limit: {opts.memory_mb}m\n"
    if opts.cpu != "normal":
        out += f"    cpu_shares: {CPU_SHARES[opts.cpu]}\n"
    if opts.privileged:
        out += "    privileged: true\n"
    if opts.capabilities:
        out += "    cap_add:\n" + "".join(f"      - {c}\n" for c in opts.capabilities)
    if opts.devices:
        rows = [f"{d.host.strip()}:{d.container.strip() or d.host.strip()}" for d in opts.devices]
        out += "    devices:\n" + "".join(f"      - {_q(r)}\n" for r in rows)
    return out


def secrets(opts: Options) -> dict[str, str]:
    """Senhas digitadas agora. Em branco fica a que já estiver no Komodo."""
    return {(e.secret_ref.strip() or e.name.strip()): e.value for e in opts.env if e.secret and e.value}


def filled_names(environment: str) -> set[str]:
    """Nomes que têm valor nas variáveis de um Stack do Komodo (NOME=valor, uma por linha)."""
    found = set()
    for line in environment.splitlines():
        m = re.match(r"\s*(?:-\s*)?[\"']?([A-Za-z_]\w*)\s*[=:]\s*(.*)", line)
        if m and m[2].strip().strip("\"'"):
            found.add(m[1])
    return found


def env_example(opts: Options) -> str:
    return "".join(f"{e.name.strip()}={'' if e.secret else e.value}\n" for e in opts.env)


def merge_environment(current: str, new: dict[str, str]) -> str:
    """Variáveis de um Stack do Komodo com as senhas novas; as outras linhas ficam como estão."""
    kept = [line for line in current.splitlines() if re.split(r"[=:]", line.strip().lstrip("- '\""), maxsplit=1)[0].strip() not in new]
    return "\n".join([*kept, *(f"{name}='{value}'" for name, value in new.items())]).strip() + "\n"


def repair_yaml(text: str) -> tuple[str, int]:
    """Desfaz as quebras de linha que um copiar e colar ou uma janela estreita põem no meio do YAML.

    Dois casos: um item "-" sozinho na linha, com o texto na seguinte; e uma aspa que abre numa linha e
    fecha em outra. Devolve o texto refeito e quantas linhas foram juntadas. Sem quebras, devolve o mesmo texto.
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out: list[str] = []
    joined = 0
    i = 0
    while i < len(lines):
        line = lines[i]
        dash = re.match(r"^(\s*)-\s*$", line)
        if dash and i + 1 < len(lines) and lines[i + 1].strip().startswith(('"', "'")):
            line = f"{dash[1]}- {lines[i + 1].strip()}"
            i += 1
            joined += 1
        # Aspa aberta e ainda não fechada: junta as linhas seguintes até fechar (no máximo 8).
        for _ in range(8):
            if line.count('"') % 2 == 0 or i + 1 >= len(lines):
                break
            line += lines[i + 1].strip()
            i += 1
            joined += 1
        out.append(line)
        i += 1
    return "\n".join(out), joined


def services(compose: str) -> dict:
    try:
        found = (yaml.safe_load(compose) or {}).get("services") or {}
        return {k: v for k, v in found.items() if isinstance(v, dict)}
    except (yaml.YAMLError, AttributeError):
        return {}


def mount(item) -> tuple[str, str, bool]:
    if isinstance(item, dict):
        return str(item.get("source") or ""), str(item.get("target") or ""), bool(item.get("read_only"))
    parts = str(item).split(":")
    return (parts[0], parts[1], "ro" in parts[2:]) if len(parts) > 1 else ("", parts[0], False)


def creates_authelia(labels) -> bool:
    """`labels`: as etiquetas de cada container ligado."""
    return any(key.lower().startswith("traefik.http.middlewares.authelia.") for item in labels for key in item)


def risks(compose: str, app_id: str) -> list[str]:
    """O que o app ganha de acesso ao servidor, em frases para a pessoa confirmar antes de publicar."""
    found: list[str] = []
    for service in services(compose).values():
        if service.get("privileged"):
            found.append("Modo privilegiado: o app controla o servidor inteiro, como se fosse o administrador.")
        if service.get("network_mode") == "host":
            found.append("Rede do servidor: o app alcança todos os serviços internos e abre portas sem passar pelo painel.")
        caps = [str(c) for c in service.get("cap_add") or []]
        if caps:
            found.append(f"Permissões do sistema ({', '.join(caps)}): o app faz ações que um container comum não faz.")
        devices = [str(d).split(":")[0] for d in service.get("devices") or []]
        if devices:
            found.append(f"Dispositivos do servidor ({', '.join(devices)}): o app acessa o aparelho direto.")
        for item in service.get("volumes") or []:
            host, _, read_only = mount(item)
            path = _path(host) if host.startswith("/") else ""
            if not path or path.startswith(f"{app_data.STACKS_DIR}/{app_id}/"):
                continue
            if path.endswith("docker.sock"):
                found.append("Controle do Docker (docker.sock): o app pode criar, alterar e apagar qualquer container, e assim controlar o servidor.")
            elif path == "/":
                found.append(f"Disco inteiro do servidor: o app pode {'ler' if read_only else 'ler, alterar e apagar'} todos os arquivos.")
            else:
                found.append(f"Pasta {path} do servidor: o app pode {'ler' if read_only else 'ler, alterar e apagar'} o que está nela.")
    return list(dict.fromkeys(found))


def labels_of(service: dict) -> dict[str, str]:
    raw = service.get("labels") or []
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    return dict(str(label).partition("=")[::2] for label in raw)


def _plain(value) -> str:
    text = "" if value is None else str(value).lower() if isinstance(value, bool) else str(value)
    return text.replace("$$", "$")


def _env(raw) -> list[dict]:
    if isinstance(raw, dict):
        pairs = list(raw.items())
    else:
        pairs = [str(item).partition("=")[::2] for item in raw or []]
    out = []
    for name, value in pairs:
        m = re.fullmatch(r"\$\{([A-Za-z_]\w*):\?[^}]*\}", str(value or ""))
        secret = bool(m) or bool(re.match(r"\$\{", str(value or "")))
        row = {"name": str(name), "value": "" if secret else _plain(value), "secret": secret}
        if m and m[1] != str(name):
            row["secret_ref"] = m[1]
        out.append(row)
    return out


def _memory(service: dict) -> Optional[int]:
    limit = service.get("mem_limit") or (((service.get("deploy") or {}).get("resources") or {}).get("limits") or {}).get("memory")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([bkmg]?)b?", str(limit or "").strip().lower())
    if not m:
        return None
    return int(float(m[1]) * {"": 1 / 1048576, "b": 1 / 1048576, "k": 1 / 1024, "m": 1, "g": 1024}[m[2]]) or None


def _extra_network_of(service: dict) -> str:
    """Primeira rede do serviço que não é a proxy nem a interna do banco. Vazio se não tiver."""
    nets = service.get("networks") or []
    names = list(nets) if isinstance(nets, dict) else [str(n) for n in nets]
    return next((n for n in names if n not in ("proxy", "internal") and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", n)), "proxy")


def read(compose: str, app_id: str, known: list[str], domain: str = "") -> Optional[dict]:
    """Formulário de um app já publicado, lido do compose dele. None se o serviço principal não existir.

    `known`: pastas de dados do catálogo; entram mesmo se o compose antigo não as montava.
    """
    found = services(compose)
    service = found.get(app_id)
    if service is None:
        return None
    labels = labels_of(service)
    rule = re.search(r"Host\(`([^`]+)`\)", labels.get(f"traefik.http.routers.{app_id}.rule", ""))
    routed = labels.get(f"traefik.http.services.{app_id}.loadbalancer.server.port", "")
    middlewares = labels.get(f"traefik.http.routers.{app_id}.middlewares", "")

    ports = []
    for item in service.get("ports") or []:
        if isinstance(item, dict):
            host, container, protocol = str(item.get("published") or ""), str(item.get("target") or ""), item.get("protocol") or "tcp"
            ip = str(item.get("host_ip") or "")
        else:
            text, _, protocol = str(item).partition("/")
            ip, host, container = (["", "", ""] + text.split(":"))[-3:]
        if host.isdigit() and container.isdigit():
            ports.append({"host": int(host), "container": int(container), "protocol": "udp" if protocol == "udp" else "tcp", "ip": ip})
    main = None if routed or not ports else ports.pop(0)

    data, folders, socket = list(known), [], False
    for item in service.get("volumes") or []:
        host, target, read_only = mount(item)
        target = _path(target)
        if host.startswith(f"{app_data.STACKS_DIR}/{app_id}/"):
            data += [] if target in data else [target]
        elif host.startswith("/") and _path(host) == DOCKER_SOCKET and target == DOCKER_SOCKET:
            socket = True  # volta como opção própria, e não como pasta
        elif host.startswith("/"):
            folders.append({"host": _plain(_path(host)), "container": _plain(target), "read_only": read_only})
    mounted = {f["container"] for f in folders}

    command = service.get("command") or ""
    shares = service.get("cpu_shares") or 1024
    restart = service.get("restart")
    restart = "no" if restart is False else str(restart or "unless-stopped").split(":")[0]
    return {
        "image": str(service.get("image") or ""),
        "port": int(routed) if routed.isdigit() else main["container"] if main else None,
        "subdomain": rule[1].removesuffix(f".{domain}") if rule else app_id,
        "auth_mode": "auth" if not routed or "authelia" in middlewares else "public",
        "rate_limit": "ratelimit" in middlewares,
        "with_postgres": f"{app_id}-db" in found,
        "with_redis": f"{app_id}-redis" in found,
        # Estado da IA salvo nas etiquetas do compose (sem segredo): a aba de detalhe reabre como está.
        "ai": {
            "enabled": labels.get("verticelab.ai.enabled") == "true",
            "model": labels.get("verticelab.ai.model") or "geral",
            "endpoint": labels.get("verticelab.ai.endpoint") or "http://ai-gateway:8080/v1",
        } if "verticelab.ai.enabled" in labels else None,
        "volumes": [p for p in data if p not in mounted],
        "options": {
            "env": _env(service.get("environment")),
            "host_port": main["host"] if main else None,
            "ports": ports,
            "host_folders": folders,
            "network": "host" if service.get("network_mode") == "host" else _extra_network_of(service),
            "restart": restart if restart in RESTART else "unless-stopped",
            "memory_mb": _memory(service),
            "cpu": "low" if shares < 1024 else "high" if shares > 1024 else "normal",
            "command": _plain(shlex.join(str(c) for c in command) if isinstance(command, list) else command),
            "devices": [{"host": p[0], "container": p[1] if len(p) > 1 else ""} for p in (str(d).split(":") for d in service.get("devices") or [])],
            "capabilities": [str(c) for c in service.get("cap_add") or [] if str(c) in CAPABILITIES],
            "privileged": bool(service.get("privileged")),
            "docker_socket": socket,
        },
    }
