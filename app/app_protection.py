"""Limite de pedidos e bloqueio por país de um app publicado com domínio: labels do Traefik no compose dele."""
import re
from typing import Optional

import yaml

COUNTRY_RE = re.compile(r"[A-Z]{2}")
RATE = {"average": "100", "burst": "50"}  # pedidos por segundo e folga, por visitante
GEO_API = "https://get.geojs.io/v1/ip/country/{ip}"


def countries_of(text: str) -> list[str]:
    """Lista de países de um texto como "BR, pt". ValueError se algum código não tiver 2 letras."""
    codes = list(dict.fromkeys(c.strip().upper() for c in text.split(",") if c.strip()))
    if not codes or not all(COUNTRY_RE.fullmatch(c) for c in codes):
        raise ValueError("Use códigos de país com 2 letras, separados por vírgula. Exemplo: BR, PT.")
    return codes


def rate_config(direct: bool) -> dict[str, str]:
    config = {f"ratelimit.{k}": v for k, v in RATE.items()}
    if not direct:
        # Pelo túnel, todo pedido chega do cloudflared: sem isto, o limite seria um só para todos os visitantes.
        config["ratelimit.sourceCriterion.requestHeaderName"] = "Cf-Connecting-Ip"
    return config


def geo_config(codes: list[str], direct: bool) -> dict[str, str]:
    # Sem api o plugin não carrega, e o Traefik tira a rota do ar (404).
    config = {"api": GEO_API, "apiTimeoutMs": "2000", "cacheSize": "1024", "forceMonthlyUpdate": "true",
              "countries": ",".join(codes), "allowLocalRequests": "true", "silentStartUp": "true"}
    if not direct:
        # A Cloudflare já informa o país. No acesso direto, o visitante poderia forjar este cabeçalho.
        config["ipGeolocationHttpHeaderField"] = "CF-IPCountry"
    return {f"plugin.geoblock.{k}": v for k, v in config.items()}


def set_middleware(labels: list, app_id: str, suffix: str, config: Optional[dict[str, str]]) -> list:
    """Liga (config) ou desliga (None) o middleware <app>-<suffix> no roteador do app, sem mexer nos outros."""
    name = f"{app_id}-{suffix}"
    prefix = f"traefik.http.middlewares.{name}."
    chain_prefix = f"traefik.http.routers.{app_id}.middlewares="
    out, chain = [], []
    for label in labels:
        text = str(label)
        if text.startswith(chain_prefix):
            chain = [c.strip() for c in text[len(chain_prefix):].split(",") if c.strip()]
        elif not text.startswith(prefix):
            out.append(label)
    target = f"{name}@docker"
    chain = [c for c in chain if c not in (target, name)]
    if config:
        chain.append(target)
        out += [f"{prefix}{key}={value}" for key, value in config.items()]
    if chain:
        out.append(f"{chain_prefix}{','.join(chain)}")
    return out


def routed_service(doc: dict, app_id: str) -> Optional[dict]:
    """Serviço que tem a rota do app. None sem domínio, com outra rota ou com labels fora do formato de lista."""
    rule = f"traefik.http.routers.{app_id}.rule="
    for service in ((doc or {}).get("services") or {}).values():
        labels = service.get("labels") if isinstance(service, dict) else None
        if isinstance(labels, list) and any(str(x).startswith(rule) for x in labels):
            return service
    return None


def is_direct(labels: list, app_id: str) -> bool:
    return f"traefik.http.routers.{app_id}.entrypoints=websecure" in map(str, labels)


def read(compose: str, app_id: str) -> dict:
    try:
        service = routed_service(yaml.safe_load(compose), app_id)
    except yaml.YAMLError:
        service = None
    if not service:
        return {"available": False, "ratelimit": False, "geoblock": False, "countries": "", "direct": False}
    return read_labels(service["labels"], app_id)


def read_labels(labels: list, app_id: str) -> dict:
    """O estado das proteções a partir das labels já lidas do serviço (mesma regra de read)."""
    pairs = dict(str(x).partition("=")[::2] for x in labels)
    chain = {c.strip().split("@")[0] for c in pairs.get(f"traefik.http.routers.{app_id}.middlewares", "").split(",")}
    return {
        "available": True,
        "ratelimit": f"{app_id}-ratelimit" in chain,
        "geoblock": f"{app_id}-geoblock" in chain,
        "countries": pairs.get(f"traefik.http.middlewares.{app_id}-geoblock.plugin.geoblock.countries", ""),
        "direct": is_direct(labels, app_id),
    }
