"""Gera tests/fixtures/portas_host_casos.json chamando as funções reais de app/main.py (sem cópia da lógica).
Só as entradas são trocadas: REPO_DIR (pasta temporária com os composes), host_net.listening_ports, _db e _container_exists."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402
import app_options  # noqa: E402


def portas_do_compose(texto):
    return main._compose_host_ports(texto)


CASOS_PORTAS = [
    "services:\n  a:\n    ports:\n      - \"8080:80\"\n      - \"127.0.0.1:9000:9000/udp\"\n",
    "services:\n  a:\n    ports:\n      - published: 7000\n        target: 7000\n      - 6000\n",
    "services:\n  a:\n    ports:\n      - \"80\"\n      - \"x:y\"\n",
    "services:\n  a:\n    image: x\n",
    "sem services: 1\n",
    "services: {}\n",
]
portas = [{"entrada": c, "esperado": portas_do_compose(c)} for c in CASOS_PORTAS]

COMPOSES = {
    "meuapp": "services:\n  a:\n    ports:\n      - \"8100:80\"\n",
    "outro": "services:\n  a:\n    ports:\n      - \"9001:9001\"\n      - \"8200:80\"\n",
}
em_uso = []
for nome, escutando in [("sem escuta", []), ("com escuta e a porta própria", [8100, 5555])]:
    with tempfile.TemporaryDirectory() as d:
        for pasta, texto in COMPOSES.items():
            (Path(d) / "App" / pasta).mkdir(parents=True)
            (Path(d) / "App" / pasta / "docker-compose.yml").write_text(texto, encoding="utf-8")
        with mock.patch.object(main, "REPO_DIR", Path(d)), mock.patch.object(main.host_net, "listening_ports", return_value=set(escutando)):
            usadas, proprias = main._host_ports_in_use("meuapp")
    em_uso.append({"nome": nome, "app": "meuapp", "pastas": COMPOSES, "escutando": escutando, "esperado": {"usadas": sorted(usadas), "proprias": proprias}})

APP = []
casos_app = [
    {"nome": "opcao de porta", "porta": 9000, "host_port": 7777, "usadas": [], "proprias": [], "extra": []},
    {"nome": "porta propria mantida", "porta": 9000, "host_port": None, "usadas": [8100], "proprias": [8100], "extra": []},
    {"nome": "porta propria em extra cai", "porta": 9000, "host_port": None, "usadas": [], "proprias": [8100], "extra": [8100]},
    {"nome": "porta interna baixa usa 8080", "porta": 80, "host_port": None, "usadas": [], "proprias": [], "extra": []},
    {"nome": "pula as ocupadas", "porta": 9000, "host_port": None, "usadas": [9000, 9001], "proprias": [], "extra": []},
]
for c in casos_app:
    opts = app_options.Options(ports=[{"host": p, "container": p, "protocol": "tcp", "ip": ""} for p in c["extra"]],
                               host_port=c["host_port"]) if c["host_port"] or c["extra"] else app_options.Options()
    req = main.PublishRequest(app_id="meuapp", image="x", port=c["porta"], options=opts)
    with mock.patch.object(main, "_host_ports_in_use", return_value=(set(c["usadas"]), c["proprias"])):
        obtido = main._app_host_port(req)
    APP.append({**c, "esperado": obtido})

Path(__file__).parent.joinpath("fixtures", "portas_host_casos.json").write_text(
    json.dumps({"portas": portas, "em_uso": em_uso, "app": APP}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print([p["esperado"] for p in portas], em_uso, [a["esperado"] for a in APP])
