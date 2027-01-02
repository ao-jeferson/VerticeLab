"""Gera tests/fixtures/app_diagnosis_completo_casos.json: /diagnosis inteiro no Python (gather + diagnose +
atualização pelo app_update.overview), com containers e estado falsos. As respostas do socket também ficam
gravadas para o teste Rust servir as mesmas. Sem Docker e sem rede. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_diagnosis as ad  # noqa: E402
import app_update  # noqa: E402
import docker  # noqa: E402

ROTULOS = {"com.docker.compose.project": "meu", "org.opencontainers.image.version": "1.2.3",
           "traefik.http.routers.meuapp.rule": "Host(`meuapp.exemplo.com`)"}
INSPECT_APP = {"Name": "/meuapp", "State": {"Status": "running", "ExitCode": 0, "OOMKilled": False,
               "StartedAt": "2026-12-31T10:00:00Z", "Health": {"Status": "healthy"}},
               "RestartCount": 0, "Config": {"Image": "app:1", "Labels": ROTULOS, "ExposedPorts": {"8080/tcp": {}}},
               "HostConfig": {"RestartPolicy": {"Name": "no"}, "Memory": 0, "NanoCpus": 0},
               "NetworkSettings": {"Networks": {"proxy": {"IPAddress": ""}}}, "Mounts": []}
INSPECT_DB = {"Name": "/meu-db-1", "State": {"Status": "exited", "ExitCode": 1}, "RestartCount": 0,
              "Config": {"Labels": {"com.docker.compose.project": "meu", "com.docker.compose.service": "db"}},
              "NetworkSettings": {"Networks": {}}}
STATS = {"cpu_stats": {"cpu_usage": {"total_usage": 2000}, "system_cpu_usage": 10000},
         "precpu_stats": {"cpu_usage": {"total_usage": 1000}, "system_cpu_usage": 5000},
         "memory_stats": {"usage": 600, "stats": {"inactive_file": 100}, "limit": 2000}}
LOGS = "\x1b[31mERROR\x1b[0m falhou ao ler\nok\nfatal: sem permissão\n"
ROTAS = [{"name": "meuapp", "ok": False, "http_code": 502}]
ESTADO = {"apps": {"meuapp": {"services": [{"service": "web", "image": "app", "major": None,
          "minor": {"tag": "1.1", "digest": "sha256:a"}}], "ignored": [], "failed": [], "auto": False}}}


class Container:
    def __init__(self, nome, attrs, stats=None, logs=""):
        self.name = nome
        self.attrs = attrs
        self.labels = attrs["Config"]["Labels"]
        self.status = attrs["State"]["Status"]
        self._stats = stats
        self._logs = logs

    def logs(self, tail):
        return self._logs.encode("utf-8")

    def stats(self, stream=False):
        return self._stats


class Lista:
    def __init__(self, cs):
        self._cs = cs

    def get(self, nome):
        for c in self._cs:
            if c.name == nome:
                return c
        raise docker.errors.NotFound("nao achou")

    def list(self, all=True, filters=None):
        projeto = filters["label"].split("=", 1)[1]
        return [c for c in self._cs if c.labels.get("com.docker.compose.project") == projeto]


class Cliente:
    def __init__(self, cs):
        self.containers = Lista(cs)


app = Container("meuapp", INSPECT_APP, stats=STATS, logs=LOGS)
db = Container("meu-db-1", INSPECT_DB)
cliente = Cliente([app, db])

class GitFalso:
    def images(self):
        return {"meuapp": {}}

with mock.patch.object(app_update, "_load", lambda: ESTADO), mock.patch.object(app_update, "_git", GitFalso(), create=True):
    atualizacao = any(a["app"] == "meuapp" and a["available"] for a in app_update.overview()["apps"])

facts = ad.gather(cliente, "meuapp", ROTAS, atualizacao)
resultado = ad.diagnose(facts)

respostas = {
    "/containers/json?all=1": [{"Id": "meuapp"}, {"Id": "meu-db-1"}],
    "/containers/meuapp/json": INSPECT_APP,
    "/containers/meu-db-1/json": INSPECT_DB,
    "/containers/meuapp/stats?stream=false": STATS,
    "/containers/meuapp/logs?stdout=1&stderr=1&tail=300": LOGS,
}
destino = RAIZ / "tests" / "fixtures" / "app_diagnosis_completo_casos.json"
destino.write_text(json.dumps({"respostas": respostas, "rotas": ROTAS, "estado": ESTADO, "apps": ["meuapp"],
                               "atualizacao": atualizacao, "resultado": resultado}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado", destino, "estado", resultado["state"], "causas", [c["id"] for c in resultado["causes"]], "atualizacao", atualizacao)
