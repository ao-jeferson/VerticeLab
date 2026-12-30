"""Gera tests/fixtures/rotas_traefik_casos.json: rotas do Traefik e o que vale como "respondeu".

Parte da lista de routers da API do Traefik (app/app_route.py::from_routers) e da regra de resposta
(app_route.responds). A checagem HTTP em si não entra no fixture: ela é o teste do envio, não da regra.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_route  # noqa: E402

ROUTERS = [
    {"name": "nextcloud@docker", "rule": "Host(`nc.exemplo.lan`)", "provider": "docker",
     "middlewares": ["nextcloud-ratelimit@docker", "nextcloud-geoblock@docker"]},
    {"name": "wiki@docker", "rule": "Host(`wiki.exemplo.lan`) && PathPrefix(`/w`)", "provider": "docker", "middlewares": []},
    {"name": "redirect-https@docker", "rule": "HostRegexp(`{host:.+}`)", "provider": "docker"},
    {"name": "painel@file", "rule": "Host(`painel.exemplo.lan`)", "provider": "file"},
    {"name": "vaultwarden@docker", "rule": "Host(`vw.exemplo.lan`)", "provider": "docker", "middlewares": ["outro@docker"]},
    {"name": "sem-regra@docker", "provider": "docker"},
]

CODIGOS = [0, 200, 204, 301, 302, 399, 401, 403, 404, 500, 503]

saida = {
    "rotas": [{"nome": "lista do Traefik", "routers": ROUTERS, "esperado": app_route.from_routers(ROUTERS)}],
    "resposta": [{"codigo": c, "esperado": app_route.responds(c)} for c in CODIGOS],
}
if __name__ == "__main__":
    destino = RAIZ / "tests" / "fixtures" / "rotas_traefik_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(saida['rotas'])} caso de rotas, {len(saida['resposta'])} de resposta, em {destino}")
