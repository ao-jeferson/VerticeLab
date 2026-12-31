"""Gera tests/fixtures/linhas_compose_casos.json: env_lines, folder_lines, port_lines e extra_lines (app_options), byte a byte."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402

BASE = {"env": [], "login_mode": "own", "host_port": None, "ports": [], "host_folders": [], "network": "proxy",
        "restart": "unless-stopped", "memory_mb": None, "cpu": "normal", "command": "", "devices": [],
        "capabilities": [], "privileged": False, "docker_socket": False}
CASOS = [
    {"nome": "vazio"},
    {"nome": "ambiente comum, com $ e aspas", "env": [{"name": " MODO ", "value": 'a"b$c', "secret": False}, {"name": "V", "value": "", "secret": False}]},
    {"nome": "ambiente com segredo", "env": [{"name": "SENHA", "value": "nao-aparece", "secret": True}]},
    {"nome": "pastas e socket", "host_folders": [{"host": "/srv/a/", "container": "/dados", "read_only": True}, {"host": "/srv/b", "container": "/b/", "read_only": False}], "docker_socket": True},
    {"nome": "portas com ip e udp", "ports": [{"host": 9000, "container": 9000, "protocol": "udp", "ip": "10.0.0.2"}, {"host": 80, "container": 8080, "protocol": "tcp", "ip": ""}]},
    {"nome": "avancado", "command": "nginx -g 'daemon off;' --x=a\\ b", "memory_mb": 512, "cpu": "high", "privileged": True,
     "capabilities": ["NET_ADMIN", "SYS_TIME"], "devices": [{"host": "/dev/fuse", "container": ""}, {"host": "/dev/dri", "container": "/dev/dri2"}]},
    {"nome": "cpu baixa e padrao", "cpu": "low", "command": "   "},
]
saida = []
for c in CASOS:
    dados = {**BASE, **{k: v for k, v in c.items() if k != "nome"}}
    opts = app_options.Options(**dados)
    saida.append({
        "nome": c["nome"], "opcoes": dados,
        "env": app_options.env_lines(opts), "pastas": app_options.folder_lines(opts),
        "portas": app_options.port_lines(opts), "extra": app_options.extra_lines(opts),
    })
Path(__file__).parent.joinpath("fixtures", "linhas_compose_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
