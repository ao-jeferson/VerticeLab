"""Gera tests/fixtures/protecao_casos.json com a saída de app/app_protection.py.

Rodar na raiz: python3 tests/gerar_protecao_casos.py. A paridade com o Rust é testada em
backend-rs/src/protecao_app.rs. Só as funções puras das labels; o YAML do compose fica no Python.
"""
import json
import sys

import yaml
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import app_protection as ap  # noqa: E402

APP = "meuapp"
BASE = [
    "traefik.enable=true",
    f"traefik.http.routers.{APP}.rule=Host(`meu.exemplo.com`)",
    f"traefik.http.routers.{APP}.entrypoints=websecure",
    f"traefik.http.routers.{APP}.tls=true",
    f"traefik.http.services.{APP}.loadbalancer.server.port=8080",
]
ROTA_SEM_TLS = [
    "traefik.enable=true",
    f"traefik.http.routers.{APP}.rule=Host(`meu.exemplo.com`)",
    f"traefik.http.routers.{APP}.entrypoints=web",
]

casos = []


def caso(titulo, operacao, **entrada):
    saida = operacao(**entrada)
    # Config como lista de pares: o JSON do Rust não guarda a ordem das chaves, e a ordem das labels importa.
    gravada = {k: (list(v.items()) if isinstance(v, dict) else v) for k, v in entrada.items()}
    casos.append({"titulo": titulo, "operacao": operacao.__name__, "entrada": gravada, "saida": saida})


def set_middleware(labels, sufixo, config, app_id=APP):
    return ap.set_middleware(labels, app_id, sufixo, config)


def read(labels, app_id=APP):
    return ap.read_labels(labels, app_id)


def countries(texto):
    try:
        return ap.countries_of(texto)
    except ValueError:
        return {"erro": True}


caso("países: texto com espaços e repetidos", countries, texto=" br, pt ,BR")
caso("países: código inválido", countries, texto="BRA, PT")
caso("países: vazio", countries, texto=" , ")
def taxa(direct):
    return ap.rate_config(direct)


def geo(codes, direct):
    return ap.geo_config(codes, direct)


caso("taxa direta", taxa, direct=True)
caso("taxa pelo túnel", taxa, direct=False)
caso("geo pelo túnel", geo, codes=["BR", "PT"], direct=False)
caso("geo direto", geo, codes=["BR"], direct=True)
caso("ligar ratelimit sem middleware", set_middleware, labels=BASE, sufixo="ratelimit",
     config=ap.rate_config(True))
caso("ligar geoblock junto de ratelimit",
     set_middleware, labels=set_middleware(BASE, "ratelimit", ap.rate_config(True)),
     sufixo="geoblock", config=ap.geo_config(["BR"], True))
caso("desligar ratelimit mantém geoblock",
     set_middleware, labels=set_middleware(set_middleware(BASE, "ratelimit", ap.rate_config(True)),
                                          "geoblock", ap.geo_config(["BR"], True)),
     sufixo="ratelimit", config=None)
caso("desligar o último middleware remove a cadeia",
     set_middleware, labels=set_middleware(BASE, "ratelimit", ap.rate_config(True)),
     sufixo="ratelimit", config=None)
caso("chain com nome sem @docker é aceito e normalizado",
     set_middleware, labels=BASE + [f"traefik.http.routers.{APP}.middlewares=x,{APP}-ratelimit"],
     sufixo="geoblock", config=ap.geo_config(["PT"], False))
caso("leitura: sem rota do app", read, labels=["traefik.enable=true"])
caso("leitura: rota sem websecure não é direta", read, labels=ROTA_SEM_TLS)
caso("leitura: direta", read, labels=BASE)
caso("leitura: com ratelimit e geoblock",
     read, labels=set_middleware(set_middleware(BASE, "ratelimit", ap.rate_config(False)),
                                 "geoblock", ap.geo_config(["BR", "PT"], False)))
caso("leitura: geoblock de outro app não conta",
     read, labels=BASE + [f"traefik.http.routers.{APP}.middlewares=outro-geoblock@docker"])

def routed(compose):
    try:
        doc = yaml.safe_load(compose)
    except yaml.YAMLError:
        return None
    service = ap.routed_service(doc, APP)
    return None if service is None else [str(x) for x in service["labels"]]


COMPOSE_BASE = """services:
  web:
    image: nginx
    labels:
      - traefik.enable=true
      - traefik.http.routers.meuapp.rule=Host(`meu.exemplo.com`)
      - traefik.http.routers.meuapp.entrypoints=websecure
"""
caso("compose: serviço com a rota", routed, compose=COMPOSE_BASE)
caso("compose: sem rota do app", routed, compose="services:\n  web:\n    labels:\n      - traefik.enable=true\n")
caso("compose: labels fora de lista não contam", routed,
     compose="services:\n  web:\n    labels:\n      traefik.http.routers.meuapp.rule: x\n")
caso("compose: YAML inválido", routed, compose="services: [")
caso("compose: sem services", routed, compose="version: '3'\n")
caso("compose: dois serviços, a rota é do segundo", routed,
     compose=COMPOSE_BASE + "  db:\n    image: postgres\n    labels:\n      - other=1\n")

saida = ROOT / "tests" / "fixtures" / "protecao_casos.json"
saida.write_text(json.dumps(casos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(casos), "casos")
