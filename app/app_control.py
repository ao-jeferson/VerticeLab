"""Leitura e controle dos containers de um app, pela API do Docker."""

from typing import Optional

LOOPBACK = ("127.", "::1")


def published_port(attrs: dict) -> Optional[int]:
    """Porta TCP que o container publica no host. A menor porta interna vem primeiro.

    HostConfig guarda a configuração mesmo com o container parado. NetworkSettings só existe
    com ele rodando, mas é a única fonte quando o Docker sorteia a porta do host.
    """
    for section, key in (("NetworkSettings", "Ports"), ("HostConfig", "PortBindings")):
        ports = (attrs.get(section) or {}).get(key) or {}
        for spec in sorted(ports, key=lambda p: int(p.split("/")[0])):
            if spec.endswith(("/udp", "/sctp")):
                continue
            for binding in ports[spec] or []:
                host_port = str(binding.get("HostPort") or "")
                if host_port.isdigit() and int(host_port) and not str(binding.get("HostIp") or "").startswith(LOOPBACK):
                    return int(host_port)
    return None


def health(attrs: dict) -> Optional[str]:
    """healthy, unhealthy ou starting. None quando a imagem não tem verificação de saúde."""
    return ((attrs.get("State") or {}).get("Health") or {}).get("Status")
