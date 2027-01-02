"""O endereço de um app no domínio chega mesmo a este servidor?

O container no ar não garante isso: o DNS ou o túnel podem levar a outro servidor, que responde
404 no lugar do app. A prova é o caminho CHECK_PATH, que o Traefik atende em qualquer domínio
e entrega ao painel: a resposta certa traz o identificador desta execução.
"""
from __future__ import annotations
import re
from typing import Optional
from urllib.parse import urlparse

import httpx

CHECK_PATH = "/.well-known/verticelab"
HOST_RE = re.compile(r"Host\(`([^`]+)`\)")


def host_of(labels: dict) -> str:
    """Domínio da primeira rota do Traefik nos rótulos do app."""
    for key, value in labels.items():
        found = HOST_RE.search(str(value)) if key.startswith("traefik.http.routers.") and key.endswith(".rule") else None
        if found:
            return found.group(1)
    return ""


async def reach(client: httpx.AsyncClient, host: str, boot_id: str) -> str:
    """here, other (respondeu, mas não este servidor), offline (não respondeu) ou unknown."""
    try:
        r = await client.get(f"https://{host}{CHECK_PATH}")
    except httpx.TimeoutException:
        return "unknown"
    except httpx.HTTPError:
        return "offline"  # Sem DNS, sem conexão ou sem certificado válido.
    try:
        if r.status_code == 200 and r.json().get("boot_id") == boot_id:
            return "here"
    except (ValueError, AttributeError):
        pass
    if r.is_redirect and (urlparse(r.headers.get("location", "")).hostname or "").endswith(".cloudflareaccess.com"):
        return "unknown"  # O login da Cloudflare vem antes: daqui não dá para ver o que há atrás.
    if r.headers.get("cf-mitigated") or r.status_code in (401, 403, 429):
        return "unknown"
    return "offline" if r.status_code >= 500 else "other"


def fix_help(host: str, direct: bool) -> str:
    if direct:
        return f"Aponte o DNS de {host} para o IP deste servidor, com as portas 80 e 443 liberadas."
    return (f"Na Cloudflare, abra o túnel deste servidor e inclua o endereço público {host}, com o serviço "
            "http://verticelab-traefik:80. Se já existir um registro de DNS com esse nome, confira antes se outro servidor o usa.")


def route_problem(routers: list, host: str) -> Optional[str]:
    """Motivo de o Traefik não atender o domínio, ou None se a rota está ativa."""
    route = next((r for r in routers if f"`{host}`" in r.get("rule", "")), None)
    if route is None:
        return "O Traefik ainda não tem a rota deste app."
    if route.get("status") != "enabled":
        return f"O Traefik recusou a rota deste app: {'; '.join(route.get('error') or []) or 'motivo não informado'}."
    return None


def container_problem(attrs: Optional[dict]) -> str:
    """O Traefik só cria a rota de container no ar, saudável e na rede proxy."""
    if attrs is None:
        return "O container do app não foi encontrado."
    state = attrs.get("State") or {}
    if state.get("Status") != "running":
        return "O container do app não está no ar. Veja os logs dele em Apps."
    health = (state.get("Health") or {}).get("Status")
    if health == "starting":
        return "O app ainda está iniciando."
    if health == "unhealthy":
        return "O app está no ar, mas acusa falha. Veja os logs dele em Apps."
    if "proxy" not in ((attrs.get("NetworkSettings") or {}).get("Networks") or {}):
        return "O container do app não está na rede proxy, por onde o Traefik chega até ele."
    return ""
