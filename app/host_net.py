"""Rede do host vista de dentro do container, lida do /proc do host (HOST_PROC)."""

import ipaddress
import os
from pathlib import Path


def _net_file(name: str) -> list[str]:
    try:
        # PID 1 do host: a rede é a do servidor, não a deste container.
        return (Path(os.getenv("HOST_PROC", "/host/proc")) / "1/net" / name).read_text().splitlines()
    except OSError:
        return []


def _hex_ip(value: str) -> int:
    """O /proc grava o endereço em hexadecimal, com os bytes invertidos."""
    return int.from_bytes(bytes.fromhex(value), "little")


def lan_ip() -> str:
    """IPv4 do servidor na interface da rota padrão; vazio se não der para descobrir."""
    routes = [line.split() for line in _net_file("route")[1:]]
    default = next((r for r in routes if len(r) > 7 and r[1] == "00000000" and r[7] == "00000000"), None)
    if not default:
        return ""
    subnets = [
        (_hex_ip(r[1]), _hex_ip(r[7])) for r in routes if len(r) > 7 and r[0] == default[0] and r[7] != "00000000"
    ]
    previous = ""
    for line in _net_file("fib_trie"):
        if "/32 host LOCAL" in line:
            address = int(ipaddress.IPv4Address(previous))
            if any(address & mask == network for network, mask in subnets):
                return previous
        elif "|--" in line:
            previous = line.split("|--")[1].strip()
    return ""


def listening_ports() -> set[int]:
    """Portas TCP já em uso no host."""
    ports = set()
    for name in ("tcp", "tcp6"):
        for line in _net_file(name)[1:]:
            fields = line.split()
            if len(fields) > 3 and fields[3] == "0A":  # LISTEN
                ports.add(int(fields[1].rsplit(":", 1)[1], 16))
    return ports


def is_private_ipv4(host: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback
