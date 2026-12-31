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
