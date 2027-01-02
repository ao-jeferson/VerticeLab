"""Endereço de um app no domínio: o nome (Host) que o Traefik atende, nas labels do compose dele."""
from __future__ import annotations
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


# ---------- várias rotas por container [C19] ----------
# Cada rota vira um router: a principal usa o nome do app, as extras app-2, app-3...
# Porta interna e HTTPS são por rota; middlewares da rota principal valem para todas.

def normalize_routes(items: list, domain: str) -> list[dict]:
    """Valida a lista pedida: subdomínio, duplicado, porta, exatamente uma principal."""
    routes, seen = [], set()
    for item in items or []:
        sub = subdomain(str(item.get("subdomain") or ""))
        if sub in seen:
            raise ValueError(f"O endereço {sub}.{domain} aparece duas vezes na lista.")
        seen.add(sub)
        port = item.get("port")
        if port is not None and not (isinstance(port, int) and 1 <= port <= 65535):
            raise ValueError("A porta interna de cada rota precisa ser um número de 1 a 65535.")
        routes.append({"subdomain": sub, "host": f"{sub}.{domain}", "primary": bool(item.get("primary")),
                       "port": port, "https": bool(item.get("https"))})
    if not routes:
        raise ValueError("O app precisa de pelo menos uma rota.")
    primaries = [r for r in routes if r["primary"]]
    if len(primaries) > 1:
        raise ValueError("Só uma rota pode ser a principal.")
    if not primaries:
        routes[0]["primary"] = True
    routes.sort(key=lambda r: not r["primary"])  # principal primeiro, resto na ordem pedida
    return routes


def _router_names(app_id: str, count: int) -> list[str]:
    return [app_id] + [f"{app_id}-{i}" for i in range(2, count + 1)]


def _is_own_router(label: str, app_id: str) -> bool:
    return bool(re.match(rf"traefik\.http\.(routers|services)\.{re.escape(app_id)}(-\d+)?\.", label))


def parse_routes(labels: list, app_id: str, domain: str) -> list[dict]:
    """Rotas atuais a partir das labels do compose (principal = router com o nome do app)."""
    pairs: dict[str, str] = {}
    for label in labels or []:
        text = str(label)
        if "=" in text:
            key, _, value = text.partition("=")
            pairs[key.strip()] = value.strip()
    routes = []
    names = sorted({m.group(1) for key in pairs
                    for m in [re.match(rf"traefik\.http\.routers\.({re.escape(app_id)}(?:-\d+)?)\.rule$", key)] if m},
                   key=lambda n: (n != app_id, n))
    for name in names:
        port = pairs.get(f"traefik.http.services.{name}.loadbalancer.server.port", "")
        https = pairs.get(f"traefik.http.routers.{name}.tls") == "true" or \
            pairs.get(f"traefik.http.services.{name}.loadbalancer.server.scheme") == "https"
        for host in _HOST_RE.findall(pairs.get(f"traefik.http.routers.{name}.rule", "")):
            routes.append({"subdomain": host.removesuffix(f".{domain}") if domain else host, "host": host,
                           "primary": name == app_id and not any(r["primary"] for r in routes),
                           "port": int(port) if port.isdigit() else None, "https": https})
    return routes


def with_routes(labels: list, app_id: str, routes: list[dict], direct: bool) -> list:
    """Troca as rotas do app pela lista, preservando middlewares e o resto das labels."""
    pairs = {}
    for label in labels or []:
        text = str(label)
        if "=" in text:
            key, _, value = text.partition("=")
            pairs[key.strip()] = value.strip()
    middlewares = pairs.get(f"traefik.http.routers.{app_id}.middlewares", "")
    out = [label for label in labels if not _is_own_router(str(label), app_id)
           and not str(label).startswith(f"traefik.http.serversTransports.{app_id}")]
    if "traefik.enable=true" not in map(str, out):
        out.append("traefik.enable=true")
    for name, route in zip(_router_names(app_id, len(routes)), routes):
        out.append(rule_label(name, route["host"]))
        if direct or route["https"]:
            out += [f"traefik.http.routers.{name}.entrypoints=websecure",
                    f"traefik.http.routers.{name}.tls=true",
                    f"traefik.http.routers.{name}.tls.certresolver=le"]
        else:
            out.append(f"traefik.http.routers.{name}.entrypoints=web")
        if middlewares:
            out.append(f"traefik.http.routers.{name}.middlewares={middlewares}")
        if route.get("port"):
            out.append(f"traefik.http.services.{name}.loadbalancer.server.port={route['port']}")
            out.append(f"traefik.http.routers.{name}.service={name}")
    return out
