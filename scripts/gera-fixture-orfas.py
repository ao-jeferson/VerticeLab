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


# --- Ajuste do host (tuning): usa a mesma função real, com a saída do script trocada ---

TUNING_CASOS = [
    {
        "nome": "várias sugestões e órfã",
        "saida": "journal=250000000\napt_cache=120000000\nautoremove=3\ntmp_old=2\nstacks=blog banco antiga \nfailed=1\n",
        "containers": [
            {"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}},
            {"Names": ["/db-1"], "Labels": {"com.docker.compose.project": "banco"}},
        ],
        "erro": False,
    },
    {
        "nome": "tudo abaixo do limite",
        "saida": "journal=100\napt_cache=0\nautoremove=0\ntmp_old=0\nstacks=blog\nfailed=0\n",
        "containers": [{"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}}],
        "erro": False,
    },
    {
        "nome": "Docker indisponível: pasta não vira órfã",
        "saida": "journal=\napt_cache=\nautoremove=0\ntmp_old=0\nstacks=antiga\nfailed=0\n",
        "containers": [],
        "erro": True,
    },
]


def roda_tuning(caso):
    ESTADO["containers"] = [Container(c["Names"][0].lstrip("/"), c["Labels"]) for c in caso["containers"]]
    ESTADO["erro"] = caso["erro"]
    original = host_admin._on_host
    host_admin._on_host = lambda script, *args, **kw: caso["saida"] if script == host_admin.TUNING_SCRIPT else ""
    try:
        return host_admin.tuning()
    finally:
        host_admin._on_host = original


tuning_saida = [{**c, "itens": roda_tuning(c)} for c in TUNING_CASOS]
destino_tuning = os.path.join(RAIZ, "tests", "fixtures", "host_tuning_casos.json")
with open(destino_tuning, "w", encoding="utf-8") as f:
    json.dump({"casos": tuning_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_tuning}")


# --- Restos de apps removidos (GET /api/host/arquivos-orfaos): lógica real de host_orphans ---

import host_orphans  # noqa: E402

RESTOS = [
    {
        "nome": "dados e compose de apps instalados e removidos",
        "linhas": [
            "9000\t/srv/stacks/blog",
            "300\t/srv/stacks/antigo",
            "4000\t/srv/stacks/stacks/antigo",
            "700\t/srv/stacks/Web",
            "50\t/srv/stacks/komodo",
            "800\t/srv/stacks/Velho-App",
            "x\t/srv/stacks/ignorado",
            "10\t/outro/lugar",
        ],
        "containers": [
            {"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}},
            {"Names": ["/WEB"], "Labels": {}},
        ],
        "erro": False,
    },
    {
        "nome": "sem nada órfão",
        "linhas": ["10\t/srv/stacks/blog"],
        "containers": [{"Names": ["/blog"], "Labels": {}}],
        "erro": False,
    },
]


def roda_restos(caso):
    ESTADO["containers"] = [Container(c["Names"][0].lstrip("/"), c["Labels"]) for c in caso["containers"]]
    ESTADO["erro"] = caso["erro"]
    original = host_orphans._lista_bruta
    host_orphans._lista_bruta = lambda: caso["linhas"]
    try:
        return host_orphans.orfaos()
    finally:
        host_orphans._lista_bruta = original


restos_saida = [{**c, "resultado": roda_restos(c)} for c in RESTOS]
destino_restos = os.path.join(RAIZ, "tests", "fixtures", "host_restos_casos.json")
with open(destino_restos, "w", encoding="utf-8") as f:
    json.dump({"casos": restos_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_restos}")


# --- Conferências (GET /api/host/conferencias): lógica real de host_checks, com o env e o find trocados ---

import host_checks  # noqa: E402

CONFERENCIAS = [
    {"nome": "tudo certo", "env": {"caminho": "/x/.env", "existe": True, "modo": "600", "ok": True, "aviso": ""}, "gravaveis": []},
    {"nome": "env legível e pasta gravável por todos", "env": {"caminho": "/x/.env", "existe": True, "modo": "644", "ok": False, "aviso": "segredos legíveis por outros usuários: deveria ser 600"}, "gravaveis": ["/srv/stacks/blog"]},
    {"nome": "env ausente", "env": {"caminho": "/x/.env", "existe": False, "ok": False, "aviso": "arquivo não encontrado"}, "gravaveis": []},
]


def roda_conferencias(caso):
    originais = (host_checks._env_info, host_checks._gravaveis_por_todos)
    host_checks._env_info = lambda: dict(caso["env"])
    host_checks._gravaveis_por_todos = lambda: list(caso["gravaveis"])
    try:
        return host_checks.conferencias()
    finally:
        host_checks._env_info, host_checks._gravaveis_por_todos = originais


conf_saida = [{**c, "resultado": roda_conferencias(c)} for c in CONFERENCIAS]
destino_conf = os.path.join(RAIZ, "tests", "fixtures", "host_conferencias_casos.json")
with open(destino_conf, "w", encoding="utf-8") as f:
    json.dump({"casos": conf_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_conf}")
