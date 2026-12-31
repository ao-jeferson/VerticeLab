"""Gera tests/fixtures/app_options_check_casos.json (app_options.check: mensagem de erro ou None) e
tests/fixtures/app_options_risks_casos.json (app_options.risks: frases de risco). Cada mensagem tem caso próprio."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402

BASE = {"env": [], "login_mode": "own", "host_port": None, "ports": [], "host_folders": [], "network": "proxy",
        "restart": "unless-stopped", "memory_mb": None, "cpu": "normal", "command": "", "devices": [],
        "capabilities": [], "privileged": False, "docker_socket": False}


def caso(nome, **mudancas):
    dados = {**BASE, **mudancas}
    return {"nome": nome, "opcoes": dados}


CASOS = [
    caso("valido"),
    caso("nome de variavel invalido", env=[{"name": "1X", "value": "a", "secret": False}]),
    caso("variavel repetida", env=[{"name": "A", "value": "1", "secret": False}, {"name": "A", "value": "2", "secret": False}]),
    caso("valor com quebra de linha", env=[{"name": "A", "value": "a\nb", "secret": False}]),
    caso("senha com aspas", env=[{"name": "S", "value": "a'b", "secret": True}]),
    caso("porta repetida", ports=[{"host": 80, "container": 8080, "protocol": "tcp", "ip": ""}], host_port=80),
    caso("pasta do servidor invalida", host_folders=[{"host": "relativa", "container": "/x", "read_only": False}]),
    caso("pasta com ..", host_folders=[{"host": "/srv/../etc", "container": "/x", "read_only": False}]),
    caso("pasta do container raiz", host_folders=[{"host": "/srv/a", "container": "/", "read_only": False}]),
    caso("duas pastas para o mesmo destino", host_folders=[
        {"host": "/srv/a", "container": "/dados", "read_only": False}, {"host": "/srv/b", "container": "/dados/", "read_only": False}]),
    caso("socket como pasta", docker_socket=True, host_folders=[{"host": "/var/run/docker.sock", "container": "/var/run/docker.sock", "read_only": False}]),
    caso("dispositivo fora de /dev", devices=[{"host": "/tmp/x", "container": "", "critical": False}]),
    caso("dispositivo em branco", devices=[{"host": " ", "container": "", "critical": False}]),
    caso("permissao desconhecida", capabilities=["NADA_DISSO"]),
    caso("comando com quebra", command="a\nb"),
    caso("comando com aspas abertas", command="echo 'aberto"),
    caso("rede do servidor com portas", network="host", ports=[{"host": 9000, "container": 9000, "protocol": "tcp", "ip": ""}]),
    caso("sem rede", network="none"),
]
saida_check = []
for c in CASOS:
    opts = app_options.Options(**c["opcoes"])
    try:
        app_options.check(opts)
        erro = None
    except ValueError as exc:
        erro = str(exc)
    saida_check.append({"nome": c["nome"], "opcoes": c["opcoes"], "erro": erro})
Path(__file__).parent.joinpath("fixtures", "app_options_check_casos.json").write_text(
    json.dumps(saida_check, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

COMPOSE_RISCO = """services:
  meuapp:
    image: x
    privileged: true
    network_mode: host
    cap_add: [NET_ADMIN, SYS_TIME]
    devices: ["/dev/fuse:/dev/fuse"]
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - /:/host:ro
      - /srv/dados:/dados
      - /srv/stacks/meuapp/proprio:/p
      - ./relativo:/r
"""
risco = [{"nome": "todos os riscos", "compose": COMPOSE_RISCO, "app": "meuapp",
          "esperado": app_options.risks(COMPOSE_RISCO, "meuapp")}]
Path(__file__).parent.joinpath("fixtures", "app_options_risks_casos.json").write_text(
    json.dumps(risco, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida_check), "casos de check;", len(risco[0]["esperado"]), "riscos")
