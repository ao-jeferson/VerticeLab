"""Gera tests/fixtures/host_logs_limpeza_casos.json com a lógica real do Python.

Cobre GET /api/host/logs-tamanho (host_logs.tamanhos) e GET /api/host/cleanup
(host_admin.cleanup_preview). Docker e o auxiliar são falsos: nada toca um
servidor real. Uso: python3 -I scripts/gera-fixture-host-logs-limpeza.py
"""
import json
import os
import sys
import types

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))

# Módulos falsos o bastante para importar host_admin/host_logs sem o SDK.
docker = types.ModuleType("docker")
docker.errors = types.SimpleNamespace(
    DockerException=type("DockerException", (Exception,), {}),
    NotFound=type("NotFound", (Exception,), {}),
)
docker.from_env = lambda **_: (_ for _ in ()).throw(docker.errors.DockerException("falso"))
docker.types = types.SimpleNamespace(Mount=object)
sys.modules["docker"] = docker
sys.modules["docker.utils"] = types.ModuleType("docker.utils")
socket_mod = types.ModuleType("docker.utils.socket")
socket_mod.frames_iter = lambda *a, **k: iter(())
sys.modules["docker.utils.socket"] = socket_mod
requests = types.ModuleType("requests")
requests.exceptions = types.SimpleNamespace(RequestException=type("RequestException", (Exception,), {}))
sys.modules["requests"] = requests

import host_admin  # noqa: E402
import host_logs  # noqa: E402

ID_A = "a" * 64
ID_B = "b" * 64
ID_C = "c" * 64

LOGS_CASOS = [
    {
        "nome": "journal e containers ordenados, nome pelo Docker",
        "linhas": [
            "5000\t/var/log/journal",
            f"300\t{ID_A}-json.log",
            f"900\t{ID_B}-json.log",
            f"100\t{ID_C}-json.log",
            "lixo",
            "x\t/var/log/journal",
            "10\t/outro-json.log.bak",
        ],
        "containers": [
            {"Id": ID_A, "Names": ["/web"]},
            {"Id": ID_B, "Names": ["/banco"]},
        ],
    },
    {
        "nome": "sem journal nem containers",
        "linhas": [],
        "containers": [],
    },
    {
        "nome": "mais de quinze containers: corta a lista, soma todos",
        "linhas": [f"{1000 - i}\t{i:064d}-json.log" for i in range(20)],
        "containers": [],
    },
]


def roda_logs(caso):
    nomes = {c["Id"]: c["Names"][0] for c in caso["containers"]}
    original_tamanhos, original_nomes = host_logs._tamanhos, host_logs._nomes_por_id
    host_logs._tamanhos = lambda: list(caso["linhas"])
    host_logs._nomes_por_id = lambda: dict(nomes)
    try:
        return host_logs.tamanhos()
    finally:
        host_logs._tamanhos, host_logs._nomes_por_id = original_tamanhos, original_nomes


LIMPEZA_CASOS = [
    {
        "nome": "quatro itens com valores",
        "itens": {
            "journal": {"saida": "bytes=12345\ncount=3\n"},
            "apt": {"saida": "bytes=0\ncount=0\n"},
            "tmp": {"saida": "item=900 /tmp/velho grande.bin\nitem=100 /var/tmp/x\nbytes=1000\ncount=2\n"},
            "docker": {"uso": {"total": 999, "leftovers": {"count": 2, "size": 300}, "unused": [], "cache": 700}},
        },
    },
    {
        "nome": "um item falha e os outros seguem",
        "itens": {
            "journal": {"erro": "O servidor não respondeu a tempo."},
            "apt": {"saida": "bytes=50\ncount=1\n"},
            "tmp": {"saida": "bytes=0\ncount=0\n"},
            "docker": {"erro": "Não foi possível ler o espaço usado pelo Docker."},
        },
    },
    {
        "nome": "saída estranha vira zero",
        "itens": {
            "journal": {"saida": "bytes=x\ncount=-1\noutra=1\n"},
            "apt": {"saida": ""},
            "tmp": {"saida": "item=x /tmp/a\nitem=5\nbytes=5\ncount=1\n"},
            "docker": {"uso": {"total": 0, "leftovers": {"count": 0, "size": 0}, "unused": [], "cache": 0}},
        },
    },
]


def roda_limpeza(caso):
    def falso_on_host(script, *args, **kw):
        for item, dado in caso["itens"].items():
            if item != "docker" and host_admin.PREVIEWS[item] == script:
                if "erro" in dado:
                    raise host_admin.HostError(dado["erro"])
                return dado["saida"]
        raise AssertionError(f"script inesperado: {script}")

    def falso_docker_usage():
        dado = caso["itens"]["docker"]
        if "erro" in dado:
            raise host_admin.HostError(dado["erro"])
        return dado["uso"]

    originais = (host_admin._on_host, host_admin.docker_usage)
    host_admin._on_host, host_admin.docker_usage = falso_on_host, falso_docker_usage
    try:
        return host_admin.cleanup_preview()
    finally:
        host_admin._on_host, host_admin.docker_usage = originais


saida = {
    "logs": [{**c, "resultado": roda_logs(c)} for c in LOGS_CASOS],
    "limpeza": [{**c, "resultado": roda_limpeza(c)} for c in LIMPEZA_CASOS],
    "scripts": dict(host_admin.PREVIEWS),
}
destino = os.path.join(RAIZ, "tests", "fixtures", "host_logs_limpeza_casos.json")
with open(destino, "w", encoding="utf-8") as f:
    json.dump(saida, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino}")
