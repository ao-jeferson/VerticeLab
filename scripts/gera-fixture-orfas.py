"""Gera tests/fixtures/host_orfas_casos.json com a lógica real de host_admin.orphan_stacks.

Um Docker falso entra no lugar do módulo docker, então nada toca um servidor real.
Uso: python3 -I scripts/gera-fixture-orfas.py
"""
import json
import os
import sys
import types

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))


import docker  # noqa: E402  (pacote real; só o acesso ao Docker é trocado)


class ErroDocker(docker.errors.DockerException):
    pass


ESTADO = {"containers": [], "erro": False}


class Container:
    def __init__(self, nome, labels):
        self.name = nome
        self.labels = labels


class FakeDocker:
    def from_env(self, **_):
        if ESTADO["erro"]:
            raise ErroDocker("Docker indisponível (falso)")
        client = types.SimpleNamespace()
        client.containers = types.SimpleNamespace(list=lambda all=True: list(ESTADO["containers"]))
        return client


docker.from_env = FakeDocker().from_env

import host_admin  # noqa: E402

CASOS = [
    {
        "nome": "pastas de apps, plataforma e órfãs",
        "containers": [
            {"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}},
            {"Names": ["/db-1"], "Labels": {"com.docker.compose.project": "banco"}},
            {"Names": ["/kopia"], "Labels": {}},
        ],
        "pastas": ["banco", "blog", "kopia", "antiga", "Maiuscula", "-travessao", "komodo", "velha-2", "web"],
        "erro": False,
    },
    {
        "nome": "Docker indisponível: nada é órfão",
        "containers": [],
        "pastas": ["antiga", "velha"],
        "erro": True,
    },
    {
        "nome": "sem pastas",
        "containers": [{"Names": ["/x"], "Labels": {}}],
        "pastas": [],
        "erro": False,
    },
]


def roda(caso):
    ESTADO["containers"] = [Container(c["Names"][0].lstrip("/"), c["Labels"]) for c in caso["containers"]]
    ESTADO["erro"] = caso["erro"]
    return host_admin.orphan_stacks(caso["pastas"])


saida = []
for caso in CASOS:
    resultado = roda(caso)
    saida.append({**caso, "saida": resultado})

destino = os.path.join(RAIZ, "tests", "fixtures", "host_orfas_casos.json")
with open(destino, "w", encoding="utf-8") as f:
    json.dump({"casos": saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino}")
