"""Busca de endereços que o usuário digita (feeds, calendários), com bloqueio de rede interna.

Recusados: loopback, link-local (inclui metadados de nuvem 169.254.169.254), não especificado, multicast, reservado
e a rede interna do Docker (172.16.0.0/12), onde ficam banco e serviços sem login.
Permitidos: a rede local da casa (10/8, 192.168/16, ULA fc00::/7), o CGNAT (Tailscale) e endereços públicos.
Checa todos os IPs resolvidos, conecta no IP checado (sem nova consulta de DNS) e repete a checagem em cada redirecionamento.
Quem chama pode passar `allow_hosts` com nomes que o painel tenha autorizado explicitamente.
"""
from __future__ import annotations


from __future__ import annotations
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT = 8.0


class UnsafeAddress(ValueError):
    """Endereço recusado: não é público ou não é http/https."""


DOCKER_NETS = (ipaddress.ip_network("172.16.0.0/12"),)
REFUSED_ADDRESS = "Esse endereço aponta para a rede interna do servidor, e isso não é permitido."


def _allowed(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    if addr.is_loopback or addr.is_link_local or addr.is_multicast or addr.is_unspecified or addr.is_reserved:
        return False
    return not any(addr in net for net in DOCKER_NETS)


def check_url(url: str, allow_hosts: frozenset[str] = frozenset()) -> str:
    """Devolve a URL se for http/https com destino público. Levanta UnsafeAddress caso contrário."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeAddress("Use um endereço que comece com http:// ou https://.")
    if parts.username or parts.password:
        raise UnsafeAddress("Endereços com usuário e senha não são aceitos.")
    host = parts.hostname.lower()
    if host in allow_hosts:
        return url.strip()
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeAddress("Não encontrei esse endereço na internet.") from exc
    for info in infos:
        if not _allowed(info[4][0]):
            raise UnsafeAddress(REFUSED_ADDRESS)
    return url.strip()


def _pin(url: str, allow_hosts: frozenset[str]) -> tuple[str, dict, dict | None]:
    """Endereço para conectar: o IP já checado, com Host e SNI do nome original (sem nova consulta de DNS)."""
    parts = urlsplit(url)
    host = parts.hostname.lower()
    if host in allow_hosts:
        return url, {}, None
    port = parts.port or (443 if parts.scheme == "https" else 80)
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    ip = infos[0][4][0]
    netloc = f"[{ip}]:{port}" if ":" in ip else f"{ip}:{port}"
    host_header = host if parts.port is None else f"{host}:{parts.port}"
    return parts._replace(netloc=netloc).geturl(), {"Host": host_header}, {"sni_hostname": host}


async def fetch(url: str, allow_hosts: frozenset[str] = frozenset(), headers: dict | None = None) -> bytes:
    """Baixa até MAX_BYTES. Cada redirecionamento passa pela mesma checagem."""
    body, _ = await fetch_checked(url, max_bytes=MAX_BYTES, too_big="A resposta é grande demais.",
                                  allow_hosts=allow_hosts, headers=headers)
    return body


async def fetch_checked(url: str, *, max_bytes: int, too_big: str, allow_hosts: frozenset[str] = frozenset(),
                        headers: dict | None = None, timeout: float = TIMEOUT) -> tuple[bytes, str]:
    """Baixa até max_bytes e devolve (corpo, tipo de conteúdo). Erros de endereço viram UnsafeAddress.
    Erros de rede (httpx.HTTPError) passam para quem chama tratar."""
    current = check_url(url, allow_hosts)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            target, pinned_headers, extensions = _pin(current, allow_hosts)
            async with client.stream("GET", target, headers={**(headers or {}), **pinned_headers},
                                     extensions=extensions) as r:
                if r.is_redirect:
                    current = check_url(urljoin(current, r.headers.get("location", "")), allow_hosts)
                    continue
                r.raise_for_status()
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > max_bytes:
                        raise UnsafeAddress(too_big)
                return bytes(body), r.headers.get("content-type", "")
    raise UnsafeAddress("Redirecionamentos demais.")
