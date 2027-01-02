"""Gera tests/fixtures/rota_app_casos.json: a resposta de GET /api/apps/{app}/route (app_route_state) para composes de exemplo.
O corpo do handler é repetido aqui sem o disco e sem o Docker; o domínio é passado como argumento, como DOMAIN."""
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_address  # noqa: E402
import app_protection  # noqa: E402
import app_route  # noqa: E402
import yaml  # noqa: E402

DOMINIO = "exemplo.com"
APP = "meuapp"


def resposta(compose: str, domain: str, em_uso_risco=None):
    service = app_protection.routed_service(yaml.safe_load(compose) or {}, APP)
    labels = app_options_labels(service)
    host = app_address.host_of(labels) if service and domain else ""
    if not host:
        return {"available": False, "domain": domain, "host": "", "subdomain": "", "routes": [], "data_risk": None}
    routes = app_route.parse_routes((service or {}).get("labels") or [], APP, domain)
    return {"available": True, "domain": domain, "host": host, "subdomain": host.removesuffix(f".{domain}"),
            "routes": routes, "data_risk": None}


def app_options_labels(service):
    if not service:
        return {}
    raw = service.get("labels") or []
    if isinstance(raw, dict):
        return {str(k): str(v) for k, v in raw.items()}
    return dict(str(label).partition("=")[::2] for label in raw)


COMPOSE_ROTA = """services:
  meuapp:
    image: x
    container_name: meuapp
    labels:
      - traefik.enable=true
      - traefik.http.routers.meuapp.rule=Host(`meuapp.exemplo.com`)
      - traefik.http.routers.meuapp.tls=true
      - traefik.http.routers.meuapp.entrypoints=websecure
      - traefik.http.services.meuapp.loadbalancer.server.port=8080
"""
COMPOSE_DUAS = COMPOSE_ROTA.replace(
    "      - traefik.http.services.meuapp.loadbalancer.server.port=8080\n",
    "      - traefik.http.routers.meuapp-2.rule=Host(`outro.exemplo.com`)\n"
    "      - traefik.http.services.meuapp.loadbalancer.server.port=8080\n"
    "      - traefik.http.services.meuapp.loadbalancer.server.scheme=https\n")
COMPOSE_SEM_ROTA = "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n"
COMPOSE_OUTRO_DOMINIO = COMPOSE_ROTA.replace("meuapp.exemplo.com", "meuapp.outro.net")

CASOS = [
    (COMPOSE_ROTA, DOMINIO),
    (COMPOSE_DUAS, DOMINIO),
    (COMPOSE_SEM_ROTA, DOMINIO),
    (COMPOSE_ROTA, ""),
    (COMPOSE_OUTRO_DOMINIO, DOMINIO),
]
saida = [{"compose": c, "dominio": d, "esperado": resposta(c, d)} for c, d in CASOS]
for caso in saida:
    caso["esperado"].pop("data_risk")  # o risco vem do disco e do Docker; o teste de paridade cobre a parte pura
Path(__file__).parent.joinpath("fixtures", "rota_app_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
