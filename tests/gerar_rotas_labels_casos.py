"""Gera tests/fixtures/rotas_labels_casos.json chamando as funções reais de app/main.py (_router_labels, com _db trocado)
e app_protection.rate_config. O trecho rl_labels de _build_app_compose é repetido aqui, sem chamar o gerador inteiro."""
import sys
import json
from pathlib import Path
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_protection  # noqa: E402
from unittest import mock  # noqa: E402
import main  # noqa: E402


def router_labels(app_id: str, direct: bool) -> str:
    # A função real de app/main.py; só a configuração do banco é trocada.
    with mock.patch.object(main, "_db", return_value={"exposure": "direct" if direct else "tunnel"}):
        return main._router_labels(app_id)


def rl_labels(app_id: str, rate_limit: bool, direct: bool) -> str:
    # Mesmo trecho de _build_app_compose (app/main.py:2593), com rate_config real.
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
