"""Gera tests/fixtures/dados_risco_casos.json com a saída de app/app_data.py (service_mounts, unsaved, version_risk).

Rodar na raiz: python3 tests/gerar_dados_risco_casos.py. A paridade com o Rust é testada em
backend-rs/src/dados_risco.rs. Só as funções puras, sem Docker.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import app_data  # noqa: E402

COMPOSE_LISTA = """services:
  meuapp:
    image: nginx
    volumes:
      - /srv/meuapp/dados:/data
      - /srv/meuapp/config:/config/
"""
COMPOSE_DICT = """services:
  meuapp:
    image: nginx
    volumes:
      - type: bind
        source: /srv/x
        target: /app/x/
      - type: volume
        source: null
        target: /ignorado
"""
COMPOSE_INVALIDO = "services: ["

casos = []


def service(titulo, compose, nome):
    casos.append({"titulo": titulo, "op": "service_mounts", "entrada": {"compose": compose, "service": nome},
                  "saida": app_data.service_mounts(compose, nome)})


def unsaved(titulo, paths, current):
    casos.append({"titulo": titulo, "op": "unsaved", "entrada": {"paths": paths, "current": list(current.items())},
                  "saida": app_data.unsaved(paths, current)})


def risco(titulo, paths, current, target, in_use):
    casos.append({"titulo": titulo, "op": "version_risk",
                  "entrada": {"paths": paths, "current": list(current.items()), "target": list(target.items()), "in_use": in_use},
                  "saida": app_data.version_risk(paths, current, target, in_use)})


service("lista: origem:destino com barra final", COMPOSE_LISTA, "meuapp")
service("dict: source e target", COMPOSE_DICT, "meuapp")
service("serviço inexistente", COMPOSE_LISTA, "outro")
service("YAML inválido", COMPOSE_INVALIDO, "meuapp")
unsaved("sem montagens: tudo não guardado", ["/data", "/cache"], {})
unsaved("pasta montada cobre subpasta", ["/data/a", "/data", "/cache"], {"/data": "/srv/d"})
unsaved("prefixo não é pasta", ["/dataset"], {"/data": "/srv/d"})
risco("em uso e apagável", ["/data"], {}, {"/data": "/srv/d"}, True)
risco("hidden: outra versão não monta", ["/data"], {"/data": "/srv/d"}, {}, False)
risco("sem risco", ["/data"], {"/data": "/srv/d"}, {"/data": "/srv/d"}, True)
risco("parado: sem perda", ["/data"], {}, {}, False)

saida = ROOT / "tests" / "fixtures" / "dados_risco_casos.json"
saida.write_text(json.dumps(casos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(casos), "casos")
