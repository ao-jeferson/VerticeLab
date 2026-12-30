"""Endereço de um app no domínio: o nome (Host) que o Traefik atende, nas labels do compose dele."""
import re
from typing import Optional

SUB_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
# Nomes que já são da plataforma (ver infra/): não podem virar endereço de app.
RESERVED = {"vertice", "komodo", "kopia", "traefik", "authelia", "www"}
HOST_RE = r"Host(`{}`)"


def subdomain(text: str) -> str:
    """Nome do endereço em minúsculas. ValueError com a orientação quando não serve."""
    name = (text or "").strip().lower()
    if not SUB_RE.fullmatch(name):
        raise ValueError("Use só letras, números e hífen, sem começar nem terminar com hífen. Exemplo: wiki.")
    if name in RESERVED:
        raise ValueError(f"{name} é nome da própria plataforma. Escolha outro.")
    return name


def responds(status_code: int) -> bool:
    """Se a rota publicada responde. 401 e 403 contam: o serviço está de pé e só pede login (o Kopia faz isso)."""
    return 200 <= status_code < 400 or status_code in (401, 403)


def rule_label(app_id: str, host: str) -> str:
    return f'traefik.http.routers.{app_id}.rule=' + HOST_RE.format(host)


def with_host(labels: list, app_id: str, host: str) -> list:
    """Troca o Host da rota do app, sem mexer no resto das labels."""
    prefix = f"traefik.http.routers.{app_id}.rule="
    out, replaced = [], False
    for label in labels:
        text = str(label)
        if text.startswith(prefix):
            if not replaced:
                out.append(rule_label(app_id, host))
                replaced = True
            continue
        out.append(label)
    return out if replaced else out + [rule_label(app_id, host)]


def hosts_in_use(services: list[dict]) -> set[str]:
    """Domínios que as labels dos serviços informados já atendem."""
    found: set[str] = set()
    for service in services:
        for label in service.get("labels") or []:
            found.update(re.findall(r"Host\(`([^`]+)`\)", str(label)))
    return found


def conflict(other_services: list[dict], host: str) -> Optional[str]:
    """Motivo de o domínio já ser usado por outro app (serviços dos outros apps), ou None."""
    if host in hosts_in_use(other_services):
        return f"{host} já é usado por outro app deste servidor. Escolha outro nome."
    return None


_HOST_RE = re.compile(r"Host\(`([^`]+)`\)")


def from_routers(routers: list[dict]) -> list[dict]:
    """Rotas do Traefik a partir dos routers do provedor docker. Sem saúde: ok e http_code vêm depois.

    Regra sem Host(...) (como o redirecionamento para HTTPS) não é app e fica de fora.
    """
    routes = []
    for r in routers:
        if r.get("provider") != "docker":
            continue
        rule = r.get("rule", "")
        m = _HOST_RE.search(rule)
        if not m:
            continue
        host = m.group(1)
        app_name = r.get("name", "").split("@")[0]
        middlewares = [str(x) for x in r.get("middlewares", [])]
        routes.append({
            "name": app_name,
            "host": host,
            "url": f"https://{host}" if host else "",
            "rule": rule,
            "ratelimit": any(x.split("@")[0] == f"{app_name}-ratelimit" for x in middlewares),
            "geoblock": any(x.split("@")[0] == f"{app_name}-geoblock" for x in middlewares),
        })
    return routes
