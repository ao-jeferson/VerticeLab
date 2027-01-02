"""Leitura e controle dos containers de um app, pela API do Docker."""

from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import docker

LOOPBACK = ("127.", "::1")


def published_port(attrs: dict, only: Optional[int] = None) -> Optional[int]:
    """Porta TCP que o container publica no host. A menor porta interna vem primeiro; `only` procura só uma.

    HostConfig guarda a configuração mesmo com o container parado. NetworkSettings só existe
    com ele rodando, mas é a única fonte quando o Docker sorteia a porta do host.
    """
    for section, key in (("NetworkSettings", "Ports"), ("HostConfig", "PortBindings")):
        ports = (attrs.get(section) or {}).get(key) or {}
        for spec in sorted(ports, key=lambda p: int(p.split("/")[0])):
            if spec.endswith(("/udp", "/sctp")) or only and spec.split("/")[0] != str(only):
                continue
            for binding in ports[spec] or []:
                host_port = str(binding.get("HostPort") or "")
                if host_port.isdigit() and int(host_port) and not str(binding.get("HostIp") or "").startswith(LOOPBACK):
                    return int(host_port)
    return None


STATUS_LABELS = {
    "running": "rodando", "exited": "parado", "created": "criado, mas não iniciado", "paused": "pausado",
    "restarting": "reiniciando", "removing": "sendo removido", "dead": "com falha",
}


def health(attrs: dict) -> Optional[str]:
    """healthy, unhealthy ou starting. None sem verificação de saúde ou fora do ar: ao parar, o Docker guarda "unhealthy"."""
    state = attrs.get("State") or {}
    return (state.get("Health") or {}).get("Status") if state.get("Status") == "running" else None


PLATFORM_PROJECT = "verticelab"
PROJECT_LABEL = "com.docker.compose.project"


class AppError(Exception):
    """Pedido recusado, com o motivo em português e o código HTTP que combina."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def app_containers(client, name: str) -> list:
    """Containers do app: os do projeto do Compose ou, sem projeto, o container com esse nome."""
    found = client.containers.list(all=True, filters={"label": f"{PROJECT_LABEL}={name}"})
    if found:
        return found
    try:
        return [client.containers.get(name)]
    except docker.errors.NotFound:
        raise AppError(f"Nenhum container de {name} foi encontrado.", 404)


# Papéis dos containers de um app, na ordem em que a tela os mostra.
ROLE_ORDER = ("app", "banco", "auxiliar", "proxy")
DB_HINTS = ("postgres", "mysql", "mariadb", "redis", "valkey", "mongo", "mssql", "cockroach", "clickhouse", "influxdb")
PROXY_HINTS = ("traefik", "caddy", "nginx-proxy", "haproxy")


def container_role(name: str, app_name: str, service: str, image: str) -> str:
    """Papel de um container dentro do app: o principal, um banco, um proxy ou um auxiliar."""
    if name == app_name or (service and service == app_name):
        return "app"
    ref = f"{service} {image.rsplit('/', 1)[-1]}".lower()
    if any(hint in ref for hint in DB_HINTS):
        return "banco"
    if any(hint in ref for hint in PROXY_HINTS):
        return "proxy"
    return "auxiliar"


def _start_order(containers: list, name: str) -> list:
    """Bancos e serviços auxiliares primeiro, o container principal por último."""
    return sorted(containers, key=lambda c: c.name == name)


def finished(attrs: dict, status: str) -> bool:
    """Tarefa de uma vez só (migração, permissão): terminou com sucesso e não tem reinício automático."""
    policy = ((attrs.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name")
    exit_code = (attrs.get("State") or {}).get("ExitCode")
    return status == "exited" and exit_code == 0 and policy not in ("always", "unless-stopped")


def _finished_task(c, name: str) -> bool:
    return c.name != name and finished(c.attrs, c.status)


def act(client, name: str, action: str) -> int:
    """Inicia, para ou reinicia o app inteiro. Devolve quantos containers mudaram."""
    containers = app_containers(client, name)
    if any(c.labels.get(PROJECT_LABEL) == PLATFORM_PROJECT for c in containers):
        raise AppError(f"{name} faz parte do VerticeLab e não é controlado por aqui.")
    order = _start_order(containers, name)
    done = [c for c in order if _finished_task(c, name)]
    failed, changed = [], 0

    def run(method: str, targets: list) -> None:
        nonlocal changed
        for c in targets:
            try:
                getattr(c, method)()
                changed += 1
            except (docker.errors.DockerException, OSError) as exc:
                failed.append(f"{c.name}: {getattr(exc, 'explanation', None) or exc}")

    if action == "start":
        # Com tudo parado não dá para separar uma tarefa concluída de um serviço parado.
        stopped = [c for c in order if c.status not in ("running", "paused", "restarting")]
        run("start", stopped if len(stopped) == len(order) else [c for c in stopped if c not in done])
        run("unpause", [c for c in order if c.status == "paused"])
    elif action == "stop":
        run("stop", [c for c in reversed(order) if c.status in ("running", "restarting", "paused")])
    elif action == "restart":
        run("restart", [c for c in order if c not in done] or order)
    elif action == "pause":
        run("pause", [c for c in order if c.status == "running"])
    elif action == "unpause":
        run("unpause", [c for c in order if c.status == "paused"])
    else:
        raise AppError("Ação inválida: use start, stop, restart, pause ou unpause.", 400)
    if failed:
        raise AppError("Nem todos os containers obedeceram. " + "; ".join(failed), 502)
    return changed


def usage_from_stats(stats: dict) -> dict:
    """Uso em uma leitura do Docker. CPU é a parte do servidor inteiro, de 0 a 100%."""
    cpu, before = stats.get("cpu_stats") or {}, stats.get("precpu_stats") or {}
    used = (cpu.get("cpu_usage") or {}).get("total_usage", 0) - (before.get("cpu_usage") or {}).get("total_usage", 0)
    total = cpu.get("system_cpu_usage", 0) - before.get("system_cpu_usage", 0)
    memory = stats.get("memory_stats") or {}
    detail = memory.get("stats") or {}
    # Cache de arquivo que o sistema devolve quando precisar não é memória do app, como em `docker stats`.
    cache = detail.get("inactive_file", detail.get("total_inactive_file", 0))
    networks = (stats.get("networks") or {}).values()
    return {
        "cpu_percent": round(100 * used / total, 1) if total > 0 and used > 0 else 0.0,
        "memory_bytes": max(memory.get("usage", 0) - cache, 0),
        "rx_bytes": sum(n.get("rx_bytes", 0) for n in networks),
        "tx_bytes": sum(n.get("tx_bytes", 0) for n in networks),
    }


def usage(client, name: str) -> dict:
    """Uso atual de cada container do app e o total."""
    containers = app_containers(client, name)

    def read(c) -> dict:
        state = c.attrs.get("State") or {}
        info = {
            "name": c.name,
            "status": c.status,
            "started_at": state.get("StartedAt") if c.status == "running" else None,
            "restarts": c.attrs.get("RestartCount", 0),
            "usage": None,
        }
        if c.status == "running":
            try:
                info["usage"] = usage_from_stats(c.stats(stream=False))
            except (docker.errors.DockerException, OSError):
                pass  # Parou durante a leitura: segue sem o uso dele.
        return info

    # Cada leitura leva cerca de 1 s, porque o Docker compara dois instantes de CPU.
    with ThreadPoolExecutor(max_workers=min(len(containers), 8)) as pool:
        items = list(pool.map(read, containers))
    readings = [i["usage"] for i in items if i["usage"]]
    total = {k: round(sum(r[k] for r in readings), 1) for k in readings[0]} if readings else None
    return {"containers": items, "total": total}
