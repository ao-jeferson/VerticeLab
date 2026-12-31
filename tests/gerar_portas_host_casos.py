"""Gera tests/fixtures/portas_host_casos.json: _compose_host_ports e _host_ports_in_use (app/main.py) sem importar o app.
As duas funções são transcritas aqui com o mesmo texto; a escuta do servidor entra como argumento (no Python vem de host_net)."""
import json
from pathlib import Path

import yaml

RESERVADAS = {80, 443, 8000, 9120, 51515}


def compose_host_ports(compose: str) -> list[int]:
    try:
        services = (yaml.safe_load(compose) or {}).get("services") or {}
    except (yaml.YAMLError, AttributeError):
        return []
    found = []
    for service in services.values():
        for item in (service or {}).get("ports") or []:
            parts = str(item).split("/")[0].split(":")
            host = item.get("published") if isinstance(item, dict) else parts[-2] if len(parts) > 1 else ""
            if str(host or "").isdigit():
                found.append(int(host))
    return found


def host_ports_in_use(composes: dict[str, str], app_id: str, escutando: set[int]) -> tuple[set[int], list[int]]:
    others: set[int] = set()
    own: list[int] = []
    for pasta, texto in composes.items():
        ports = compose_host_ports(texto)
        if pasta == app_id:
            own = ports
        else:
            others.update(ports)
    return RESERVADAS | others | (escutando - set(own)), own


CASOS_PORTAS = [
    "services:\n  a:\n    ports:\n      - \"8080:80\"\n      - \"127.0.0.1:9000:9000/udp\"\n",
    "services:\n  a:\n    ports:\n      - published: 7000\n        target: 7000\n      - 6000\n",
    "services:\n  a:\n    ports:\n      - \"80\"\n      - \"x:y\"\n",
    "services:\n  a:\n    image: x\n",
    "sem services: 1\n",
    "services: {}\n",
]
portas = [{"entrada": c, "esperado": compose_host_ports(c)} for c in CASOS_PORTAS]

composes = {
    "meuapp": "services:\n  a:\n    ports:\n      - \"8100:80\"\n",
    "outro": "services:\n  a:\n    ports:\n      - \"9001:9001\"\n      - \"8200:80\"\n",
}
conjuntos = [
    {"nome": "sem escuta", "pastas": composes, "app": "meuapp", "escutando": [], "esperado": None},
    {"nome": "com escuta e a porta própria", "pastas": composes, "app": "meuapp", "escutando": [8100, 5555], "esperado": None},
]
for c in conjuntos:
    usados, own = host_ports_in_use(c["pastas"], c["app"], set(c["escutando"]))
    c["esperado"] = {"usadas": sorted(usados), "proprias": own}

Path(__file__).parent.joinpath("fixtures", "portas_host_casos.json").write_text(
    json.dumps({"portas": portas, "em_uso": conjuntos, "reservadas": sorted(RESERVADAS)}, ensure_ascii=False, indent=2) + "\n",
    encoding="utf-8")
for p in portas:
    print(repr(p["entrada"][:30]), p["esperado"])
for c in conjuntos:
    print(c["nome"], c["esperado"])


def app_host_port(porta: int, host_port: int | None, usadas: set[int], proprias: list[int], extra: set[int]):
    """Transcrição de _app_host_port (app/main.py:2555). Erro vira None."""
    if host_port:
        return host_port
    if proprias and proprias[0] not in extra:
        return proprias[0]
    usadas = usadas | extra
    port = porta if porta >= 1024 else 8080
    while port in usadas:
        port += 1
    return port if port <= 65535 else None


casos_app = [
    {"nome": "opcao de porta", "porta": 9000, "host_port": 7777, "usadas": [], "proprias": [], "extra": []},
    {"nome": "porta propria mantida", "porta": 9000, "host_port": None, "usadas": [8100], "proprias": [8100], "extra": []},
    {"nome": "porta propria em extra cai", "porta": 9000, "host_port": None, "usadas": [], "proprias": [8100], "extra": [8100]},
    {"nome": "porta interna baixa usa 8080", "porta": 80, "host_port": None, "usadas": [], "proprias": [], "extra": []},
    {"nome": "pula as ocupadas", "porta": 9000, "host_port": None, "usadas": [9000, 9001], "proprias": [], "extra": []},
    {"nome": "sem porta livre", "porta": 65535, "host_port": None, "usadas": [65535], "proprias": [], "extra": []},
]
for c in casos_app:
    c["esperado"] = app_host_port(c["porta"], c["host_port"], set(c["usadas"]), c["proprias"], set(c["extra"]))
dados = json.loads(Path(__file__).parent.joinpath("fixtures", "portas_host_casos.json").read_text(encoding="utf-8"))
dados["app"] = casos_app
Path(__file__).parent.joinpath("fixtures", "portas_host_casos.json").write_text(
    json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print([(c["nome"], c["esperado"]) for c in casos_app])
