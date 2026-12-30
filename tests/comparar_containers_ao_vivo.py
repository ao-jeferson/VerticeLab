"""Lado Python da comparação ao vivo dos containers: as condições de app que o painel calcula no Docker de agora.

Monta as entradas como main._build_containers (nome, projeto, situação, saúde, terminou) e passa por
alerts.app_conditions. Imprime JSON ordenado. A job de CI compara com o que o Rust imprime no mesmo Docker.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
import app_control  # noqa: E402
import docker  # noqa: E402
import host_helper  # noqa: E402


def condicoes():
    entradas = []
    for c in docker.from_env().containers.list(all=True):
        if host_helper.LABEL in c.labels:
            continue
        entradas.append({
            "name": c.name,
            "project": c.labels.get("com.docker.compose.project", "avulso"),
            "status": c.status,
            "health": app_control.health(c.attrs),
            "finished": app_control.finished(c.attrs, c.status),
        })
    return alerts.app_conditions(entradas)


if __name__ == "__main__":
    print(json.dumps(condicoes(), sort_keys=True, ensure_ascii=False))
