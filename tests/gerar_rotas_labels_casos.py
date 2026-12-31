"""Gera tests/fixtures/rotas_labels_casos.json: _router_labels e os labels de limite de requisições do _build_app_compose.
_router_labels lê a configuração do banco no Python; aqui o texto é o mesmo do app/main.py, com o modo passado direto.
Os labels de limite vêm de app_protection.rate_config (o módulo real)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_protection  # noqa: E402


def router_labels(app_id: str, direct: bool) -> str:
    # Transcrição de _router_labels (app/main.py:2488), sem o acesso ao banco.
    if not direct:
        return f'      - "traefik.http.routers.{app_id}.entrypoints=web"'
    return "\n".join([
        f'      - "traefik.http.routers.{app_id}.entrypoints=websecure"',
        f'      - "traefik.http.routers.{app_id}.tls=true"',
        f'      - "traefik.http.routers.{app_id}.tls.certresolver=le"',
    ])


def rl_labels(app_id: str, rate_limit: bool, direct: bool) -> str:
    # Transcrição do trecho rl_labels de _build_app_compose (app/main.py:2593).
    if not rate_limit:
        return ""
    return "".join(
        f'\n      - "traefik.http.middlewares.{app_id}-ratelimit.{key}={value}"'
        for key, value in app_protection.rate_config(direct).items()
    )


saida = []
for app in ["meuapp", "calibre-web"]:
    for direto in [False, True]:
        saida.append({"app": app, "direto": direto, "router": router_labels(app, direto),
                      "limite": rl_labels(app, True, direto), "sem_limite": rl_labels(app, False, direto)})
Path(__file__).parent.joinpath("fixtures", "rotas_labels_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
