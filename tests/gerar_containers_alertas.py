"""Gera tests/fixtures/containers_alertas_casos.json: o que o alerta de app usa de cada container.

A visão (name, status, project, health, finished) segue _build_containers em app/main.py, sem a parte
de ícones e URLs. O Python também calcula as condições de app (alerts.app_conditions). O Rust
(backend-rs/src/alertas_containers.rs) tem de dar a mesma visão e as mesmas condições.
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
import app_control  # noqa: E402

HELPER = "verticelab.helper"
PROJETO = "com.docker.compose.project"


def attrs(status, exit_code=0, health=None, policy="no", image="imagem:teste"):
    estado = {"Status": status, "ExitCode": exit_code}
    if health is not None:
        estado["Health"] = {"Status": health}
    return {"State": estado, "HostConfig": {"RestartPolicy": {"Name": policy}}, "Config": {"Image": image}}


def visao(container):
    """Mesmo que _build_containers faz para o alerta; devolve None se for do painel."""
    labels = container["labels"]
    if HELPER in labels:
        return None
    a = container["attrs"]
    status = a["State"]["Status"]
    return {
        "name": container["name"],
        "status": status,
        "project": labels.get(PROJETO, "avulso"),
        "health": app_control.health(a),
        "finished": app_control.finished(a, status),
    }


CASOS = [
    {"nome": "rodando e saudável", "containers": [
        {"name": "web", "labels": {PROJETO: "blog"}, "attrs": attrs("running", health="healthy")}]},
    {"nome": "rodando sem verificação de saúde", "containers": [
        {"name": "cache", "labels": {}, "attrs": attrs("running")}]},
    {"nome": "saúde falhando", "containers": [
        {"name": "blog-db", "labels": {PROJETO: "blog"}, "attrs": attrs("running", health="unhealthy")}]},
    {"nome": "parado e tarefa terminada", "containers": [
        {"name": "migra", "labels": {PROJETO: "blog"}, "attrs": attrs("exited", 0, policy="no")}]},
    {"nome": "parado com reinício automático", "containers": [
        {"name": "api", "labels": {PROJETO: "vikunja"}, "attrs": attrs("exited", 0, policy="unless-stopped")}]},
    {"nome": "parado com erro", "containers": [
        {"name": "worker", "labels": {PROJETO: "x"}, "attrs": attrs("exited", 1, policy="no")}]},
    {"nome": "criado e reiniciando", "containers": [
        {"name": "novo", "labels": {}, "attrs": attrs("created")},
        {"name": "x-app", "labels": {PROJETO: "x"}, "attrs": attrs("restarting")}]},
    {"nome": "pertence ao painel: fica de fora", "containers": [
        {"name": "painel", "labels": {HELPER: "1", PROJETO: "verticelab"}, "attrs": attrs("exited", 1)}]},
    {"nome": "vários do mesmo projeto", "containers": [
        {"name": "x-app", "labels": {PROJETO: "x"}, "attrs": attrs("dead")},
        {"name": "x-cache", "labels": {PROJETO: "x"}, "attrs": attrs("running", health="unhealthy")},
        {"name": "x", "labels": {PROJETO: "x"}, "attrs": attrs("removing")}]},
    {"nome": "projeto vazio cai no nome do container", "containers": [
        {"name": "solo", "labels": {PROJETO: ""}, "attrs": attrs("paused")}]},
]

saida = []
for caso in CASOS:
    visoes = [v for v in (visao(c) for c in caso["containers"]) if v is not None]
    saida.append({"nome": caso["nome"], "containers": caso["containers"], "visao": visoes,
                  "condicoes": alerts.app_conditions(visoes)})

if __name__ == "__main__":
    destino = RAIZ / "tests" / "fixtures" / "containers_alertas_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(saida)} casos em {destino}")
    for caso in saida:
        print(caso["nome"], "->", [c["text"] for c in caso["condicoes"]])
