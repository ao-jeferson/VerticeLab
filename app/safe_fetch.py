"""Busca de endereços que o usuário digita (feeds, calendários, páginas de status), com bloqueio de rede interna.

O servidor só fala com endereços públicos. Endereços de loopback, rede local, link-local (metadados de nuvem),
reservados e multicast são recusados, inclusive quando um nome de domínio aponta para eles, e em cada redirecionamento.
Quem chama pode passar `allow_hosts` com nomes que o painel tenha autorizado explicitamente.
"""

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 2 * 1024 * 1024
MAX_REDIRECTS = 3
TIMEOUT = 8.0


class UnsafeAddress(ValueError):
    """Endereço recusado: não é público ou não é http/https."""


def _public(ip: str) -> bool:
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not (addr.is_multicast or addr.is_loopback or addr.is_link_local or addr.is_private)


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
        if not _public(info[4][0]):
            raise UnsafeAddress("Esse endereço aponta para a rede interna do servidor, e isso não é permitido.")
    return url.strip()


async def fetch(url: str, allow_hosts: frozenset[str] = frozenset(), headers: dict | None = None) -> bytes:
    """Baixa até MAX_BYTES. Cada redirecionamento passa pela mesma checagem."""
    current = check_url(url, allow_hosts)
    async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            async with client.stream("GET", current, headers=headers or {}) as r:
                if r.is_redirect:
                    current = check_url(urljoin(current, r.headers.get("location", "")), allow_hosts)
                    continue
                r.raise_for_status()
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_BYTES:
                        raise UnsafeAddress("A resposta é grande demais.")
                return bytes(body)
    raise UnsafeAddress("Redirecionamentos demais.")
