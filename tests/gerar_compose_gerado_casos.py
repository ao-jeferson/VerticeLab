"""Gera tests/fixtures/compose_gerado_casos.json chamando _build_app_compose real de app/main.py (e _fill_address).
Entradas trocadas: DOMAIN, o modo do roteador (_db), o catálogo (_known_app), o disco (host_disks.install_volumes),
REPO_DIR (montagens mantidas) e a escuta do servidor. Os valores calculados (portas, pastas) são guardados no caso,
para o Rust receber as mesmas entradas."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_data  # noqa: E402
import app_options  # noqa: E402
import main  # noqa: E402

CASOS = [
    {"nome": "tunel com dominio", "dominio": "exemplo.com", "direto": False, "req": {"app_id": "meuapp", "image": "nginx:1", "port": 80, "subdomain": "app", "auth_mode": "auth", "rate_limit": True}},
    {"nome": "direto com dominio e postgres", "dominio": "exemplo.com", "direto": True, "req": {"app_id": "meuapp", "image": "nginx:1", "port": 80, "auth_mode": "public", "with_postgres": True}},
    {"nome": "sem dominio, porta do host", "dominio": "", "direto": False, "req": {"app_id": "meuapp", "image": "nginx:1", "port": 80, "auth_mode": "public"}},
    {"nome": "rede do servidor", "dominio": "exemplo.com", "direto": False, "req": {"app_id": "meuapp", "image": "nginx:1", "port": 80, "options": {"network": "host", "memory_mb": 256, "restart": "no"}}},
    {"nome": "opcoes avancadas", "dominio": "exemplo.com", "direto": False, "req": {"app_id": "meuapp", "image": "x:2", "port": 80, "auth_mode": "auth",
        "options": {"env": [{"name": "MODO", "value": "a$b", "secret": False}, {"name": "SENHA", "value": "", "secret": True}],
                    "ports": [{"host": 9000, "container": 9000, "protocol": "udp", "ip": ""}],
                    "host_folders": [{"host": "/srv/x", "container": "/x", "read_only": True}], "cpu": "low", "command": "a 'b c'",
                    "capabilities": ["NET_ADMIN"], "network": "minha_rede", "restart": "on-failure"}}},
]

saida = []
for caso in CASOS:
    req = main.PublishRequest(**caso["req"])
    with tempfile.TemporaryDirectory() as d:
        with mock.patch.object(main, "DOMAIN", caso["dominio"]), \
             mock.patch.object(main, "_db", return_value={"exposure": "direct" if caso["direto"] else "tunnel"}), \
             mock.patch.object(main, "_known_app", return_value={"volumes": ["/var/lib/app"]}), \
             mock.patch.object(main, "_app_details", return_value={}), \
             mock.patch.object(main, "REPO_DIR", Path(d)), \
             mock.patch.object(main.host_disks, "install_volumes", return_value=[]), \
             mock.patch.object(main.host_net, "listening_ports", return_value=set()), \
             mock.patch.object(main.admin_sync, "read_setting", return_value="10.0.0.5"):
            pastas = app_data.mounts(req.app_id, ["/var/lib/app"], {}, app_data.STACKS_DIR)
            texto = main._build_app_compose(req)
            porta_host = main._app_host_port(req) if not caso["dominio"] else None
    saida.append({"nome": caso["nome"], "requisicao": caso["req"], "dominio": caso["dominio"], "direto": caso["direto"],
                  "pastas": list(pastas.items()), "porta_host": porta_host, "esperado": texto})

Path(__file__).parent.joinpath("fixtures", "compose_gerado_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for s in saida:
    print(s["nome"], len(s["esperado"]))
