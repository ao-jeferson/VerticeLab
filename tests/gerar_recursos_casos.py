"""Gera tests/fixtures/recursos_app_casos.json com a saída de app/recursos_app.py resources().

Rodar na raiz: python3 tests/gerar_recursos_casos.py. A paridade com o Rust é testada em
backend-rs/src/recursos_app.rs. Só a lista de containers, sem Docker.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import recursos_app  # noqa: E402

APP = "meuapp"


def c(nome, imagem, status="running", projeto=APP, servico=""):
    return {"name": nome, "image": imagem, "status": status, "project": projeto, "service": servico}


casos = [
    ("sem containers", []),
    ("só o app, pelo nome", [c(APP, "nginx:1")]),
    ("app com banco e proxy do projeto",
     [c(f"{APP}-db", "postgres:16", servico="db"), c(APP, "meu/app:2", servico=APP),
      c(f"{APP}-proxy", "traefik:v3", servico="proxy"), c(f"{APP}-cache", "redis:7", servico="cache")]),
    ("container de mesmo nome fora do projeto entra",
     [c(APP, "meu/app:2", projeto="outro", servico="x")]),
    ("auxiliar e ordem por nome",
     [c(f"{APP}-z", "busybox", servico="z"), c(f"{APP}-a", "busybox", servico="a"), c(APP, "meu/app:2", servico=APP)]),
    ("container de outro projeto não entra", [c("outro", "nginx", projeto="outro")]),
    ("imagem com registro: papel pelo último trecho",
     [c(f"{APP}-banco", "ghcr.io/x/mariadb:10", servico="banco")]),
    ("sem serviço: nome do app vale como app", [c(APP, "nginx", servico="")]),
    ("status diferente de running é mantido", [c(APP, "nginx", status="exited")]),
]
saida = [{"titulo": t, "entrada": e, "app": APP, "saida": recursos_app.resources(e, APP)} for t, e in casos]
destino = ROOT / "tests" / "fixtures" / "recursos_app_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
