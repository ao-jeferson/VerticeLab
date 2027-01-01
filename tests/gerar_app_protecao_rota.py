"""Gera tests/fixtures/app_protecao_rota_casos.json a partir do Python real.

Cobre a parte pura de GET /api/apps/{id}/protection (app_protection.read) e de
GET /api/apps/{id}/route (routed_service, host_of, parse_routes), sem o data_risk,
que depende do Docker e do Git e é conferido pelo harness de paridade HTTP.
Uso: python3 tests/gerar_app_protecao_rota.py (com pyyaml e httpx instalados)
"""
import json
import sys
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_address  # noqa: E402
import app_options  # noqa: E402
import app_protection  # noqa: E402
import app_route  # noqa: E402


def rota(compose: str, app_id: str, domain: str) -> dict:
    """Mesmo corpo de main.app_route_state, sem o data_risk."""
    service = app_protection.routed_service(yaml.safe_load(compose) or {}, app_id)
    host = app_address.host_of(app_options.labels_of(service)) if service and domain else ""
    if not host:
        return {"available": False, "domain": domain, "host": "", "subdomain": "", "routes": []}
    routes = app_route.parse_routes((service or {}).get("labels") or [], app_id, domain)
    return {"available": True, "domain": domain, "host": host, "subdomain": host.removesuffix(f".{domain}"),
            "routes": routes}


def labels(*itens: str) -> str:
    return yaml.safe_dump({"services": {"wiki": {"image": "x", "labels": list(itens)}}}, sort_keys=False)


R = "traefik.http.routers.wiki"
CASOS = [
    ("sem_labels", "services:\n  wiki:\n    image: x\n", "wiki", "casa.com"),
    ("vazio", "", "wiki", "casa.com"),
    ("yaml_quebrado", "services: [\n", "wiki", "casa.com"),
    ("raiz_lista", "- a\n- b\n", "wiki", "casa.com"),
    ("services_lista", "services:\n  - a\n", "wiki", "casa.com"),
    ("servico_nao_dict", "services:\n  wiki: texto\n", "wiki", "casa.com"),
    ("labels_dict", "services:\n  wiki:\n    labels:\n      traefik.http.routers.wiki.rule: Host(`wiki.casa.com`)\n", "wiki", "casa.com"),
    ("rota_simples", labels(f"{R}.rule=Host(`wiki.casa.com`)", f"{R}.entrypoints=web"), "wiki", "casa.com"),
    ("sem_dominio", labels(f"{R}.rule=Host(`wiki.casa.com`)"), "wiki", ""),
    ("direto_com_protecao", labels(
        f"{R}.rule=Host(`wiki.casa.com`)", f"{R}.entrypoints=websecure", f"{R}.tls=true",
        f"{R}.middlewares=wiki-ratelimit@docker, wiki-geoblock@docker,outro",
        "traefik.http.middlewares.wiki-geoblock.plugin.geoblock.countries=BR,PT",
        "traefik.http.middlewares.wiki-ratelimit.ratelimit.average=100"), "wiki", "casa.com"),
    ("so_geoblock_sem_arroba", labels(f"{R}.rule=Host(`wiki.casa.com`)", f"{R}.middlewares=wiki-geoblock"), "wiki", "casa.com"),
    ("middleware_de_outro_app", labels(f"{R}.rule=Host(`wiki.casa.com`)", f"{R}.middlewares=blog-ratelimit@docker"), "wiki", "casa.com"),
    ("chave_repetida_vale_a_ultima", labels(
        f"{R}.rule=Host(`velho.casa.com`)", f"{R}.middlewares=wiki-ratelimit@docker",
        f"{R}.rule=Host(`wiki.casa.com`)", f"{R}.middlewares="), "wiki", "casa.com"),
    ("varias_rotas", labels(
        "traefik.http.routers.wiki-3.rule=Host(`c.casa.com`)",
        "traefik.http.services.wiki-3.loadbalancer.server.port=8443",
        "traefik.http.services.wiki-3.loadbalancer.server.scheme=https",
        "traefik.http.routers.wiki-2.rule=Host(`b.casa.com`) || Host(`b2.casa.com`)",
        "traefik.http.routers.wiki-2.tls=true",
        f"{R}.rule=Host(`wiki.casa.com`)",
        "traefik.http.services.wiki.loadbalancer.server.port=3000",
        "traefik.http.routers.wiki-x.rule=Host(`x.casa.com`)",
        "traefik.http.routers.wikix.rule=Host(`y.casa.com`)"), "wiki", "casa.com"),
    ("porta_nao_numerica", labels(f"{R}.rule=Host(`wiki.casa.com`)",
                                  "traefik.http.services.wiki.loadbalancer.server.port=abc"), "wiki", "casa.com"),
    ("espacos_na_label", labels(f" {R}.rule = Host(`wiki.casa.com`) ", f"{R}.tls = true"), "wiki", "casa.com"),
    ("host_de_outro_dominio", labels(f"{R}.rule=Host(`wiki.outro.net`)"), "wiki", "casa.com"),
    ("regra_sem_host", labels(f"{R}.rule=PathPrefix(`/wiki`)"), "wiki", "casa.com"),
    ("primeira_regra_de_outro_router", labels(
        "traefik.http.routers.extra.rule=Host(`extra.casa.com`)", f"{R}.rule=Host(`wiki.casa.com`)"), "wiki", "casa.com"),
    ("rota_em_outro_servico", "services:\n  db:\n    image: pg\n  web:\n    labels:\n"
                              "      - traefik.http.routers.wiki.rule=Host(`wiki.casa.com`)\n", "wiki", "casa.com"),
    ("label_nao_texto", "services:\n  wiki:\n    labels:\n      - traefik.http.routers.wiki.rule=Host(`wiki.casa.com`)\n"
                        "      - 80\n      - true\n", "wiki", "casa.com"),
    ("app_com_ponto", labels("traefik.http.routers.a.b.rule=Host(`ab.casa.com`)",
                             "traefik.http.routers.aXb.rule=Host(`axb.casa.com`)"), "a.b", "casa.com"),
    ("label_sem_igual", labels(f"{R}.rule=Host(`wiki.casa.com`)", "traefik.enable"), "wiki", "casa.com"),
]

saida = {"casos": []}
for nome, compose, app_id, domain in CASOS:
    caso = {"nome": nome, "compose": compose, "app": app_id, "dominio": domain}
    try:
        caso["protecao"] = app_protection.read(compose, app_id)
    except Exception:
        caso["protecao"] = "erro"
    try:
        caso["rota"] = rota(compose, app_id, domain)
    except Exception:
        caso["rota"] = "erro"
    saida["casos"].append(caso)
destino = RAIZ / "tests" / "fixtures" / "app_protecao_rota_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gerado", destino, len(saida["casos"]), "casos")
