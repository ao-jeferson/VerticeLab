"""Rede do host vista de dentro do container, lida do /proc do host (HOST_PROC)."""
from __future__ import annotations


from __future__ import annotations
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


def _decode_address(hex_ip: str) -> str:
    """Endereço do /proc/net: IPv4 em 8 hex, IPv6 em 4 palavras de 8 hex, bytes invertidos."""
    try:
        raw = b"".join(bytes.fromhex(hex_ip[i:i + 8])[::-1] for i in range(0, len(hex_ip), 8))
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return ""


# Estado de escuta no /proc/net: TCP LISTEN = 0A; UDP sem conexão (bound) = 07.
_LISTEN_STATE = {"tcp": "0A", "tcp6": "0A", "udp": "07", "udp6": "07"}


def parse_sockets(lines_by_file: dict[str, list[str]]) -> list[dict]:
    """Sockets em escuta a partir das linhas de /proc/1/net/{tcp,tcp6,udp,udp6}. Pura, testável."""
    sockets = []
    seen = set()
    for name, lines in lines_by_file.items():
        protocol = "udp" if name.startswith("udp") else "tcp"
        for line in lines[1:]:
            fields = line.split()
            if len(fields) < 10 or fields[3] != _LISTEN_STATE[name]:
                continue
            hex_ip, _, hex_port = fields[1].rpartition(":")
            try:
                port = int(hex_port, 16)
            except ValueError:
                continue
            address = _decode_address(hex_ip)
            inode = fields[9]
            key = (protocol, address, port)
            if key in seen:
                continue
            seen.add(key)
            sockets.append({
                "porta": port,
                "protocolo": protocol,
                "endereco": address,
                "inode": inode,
            })
    return sorted(sockets, key=lambda s: (s["porta"], s["protocolo"], s["endereco"]))


def listening_sockets() -> list[dict]:
    """Cada socket em escuta no host: porta, protocolo, endereço e inode do socket."""
    return parse_sockets({name: _net_file(name) for name in _LISTEN_STATE})


def socket_owners(inodes: set[str], proc_root: Path | None = None) -> dict[str, dict]:
    """inode do socket -> processo dono, varrendo /proc/<pid>/fd do host.

    Sem permissão para ler o fd de outro processo, o inode simplesmente não
    entra no mapa: quem chama mostra "não identificado", nunca um dono inventado.
    """
    root = proc_root or Path(os.getenv("HOST_PROC", "/host/proc"))
    wanted = {str(i) for i in inodes if i and i != "0"}
    owners: dict[str, dict] = {}
    if not wanted:
        return owners
    try:
        pids = [p for p in root.iterdir() if p.name.isdigit()]
    except OSError:
        return owners
    for pid_dir in pids:
        if len(owners) >= len(wanted):
            break
        try:
            fds = list((pid_dir / "fd").iterdir())
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if not target.startswith("socket:["):
                continue
            inode = target[len("socket:["):-1]
            if inode not in wanted or inode in owners:
                continue
            owners[inode] = _process_info(pid_dir)
    return owners


def _process_info(pid_dir: Path) -> dict:
    def read(name: str) -> str:
        try:
            return (pid_dir / name).read_text(errors="replace")
        except OSError:
            return ""

    comm = read("comm").strip()
    cmdline = read("cmdline").split("\0")[0].strip()
    process = comm or (cmdline.rsplit("/", 1)[-1] if cmdline else "")
    container_id = ""
    for line in read("cgroup").splitlines():
        # .../docker/<id de 64 hex> ou .../docker-<id>.scope
        for part in line.replace("-", "/").split("/"):
            if len(part) == 64 and all(c in "0123456789abcdef" for c in part):
                container_id = part
    return {
        "processo": process,
        "pid": int(pid_dir.name),
        "container_id": container_id,
    }


def is_private_ipv4(host: str) -> bool:
    try:
        ip = ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return ip.is_private and not ip.is_loopback
