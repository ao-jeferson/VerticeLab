"""Gera tests/fixtures/app_diagnostico_leitura_casos.json: gather do app/app_diagnosis.py com containers falsos.

Usa a função gather real, com um cliente falso no lugar do Docker. Sem socket e sem rede.
A porta (probe_port) é sempre None aqui: o teste da porta fica no I/O da rota.
Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys

raiz = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(raiz / "app"))
import app_diagnosis as ad  # noqa: E402
import docker  # noqa: E402


class Container:
    def __init__(self, nome, inspect, stats=None, stats_falha=False, logs=""):
        self.name = nome
        self.attrs = inspect
        self.labels = (inspect.get("Config") or {}).get("Labels") or {}
        self.status = (inspect.get("State") or {}).get("Status", "")
        self._stats = stats
        self._stats_falha = stats_falha
        self._logs = logs

    def logs(self, tail):
        return self._logs.encode("utf-8")

    def stats(self, stream=False):
        if self._stats_falha:
            raise RuntimeError("sem leitura")
        return self._stats


class Lista:
    def __init__(self, containers):
        self._c = containers

    def get(self, nome):
        for c in self._c:
            if c.name == nome:
                return c
        raise docker.errors.NotFound("nao achou")

    def list(self, all=True, filters=None):
        projeto = filters["label"].split("=", 1)[1]
        return [c for c in self._c if c.labels.get("com.docker.compose.project") == projeto]


class Cliente:
    def __init__(self, containers):
        self.containers = Lista(containers)


def inspect(status="running", exit_code=0, restart_count=0, oom=False, labels=None, redes=None,
            politica="no", health=None, portas=("8080/tcp",), montagens=None):
    estado = {"Status": status, "ExitCode": exit_code, "OOMKilled": oom}
    if health:
        estado["Health"] = {"Status": health}
    return {
        "State": estado,
        "RestartCount": restart_count,
        "Config": {"Image": "app:1", "Labels": labels or {}, "ExposedPorts": {p: {} for p in portas}},
        "HostConfig": {"RestartPolicy": {"Name": politica}, "Memory": 0, "NanoCpus": 0},
        "NetworkSettings": {"Networks": redes if redes is not None else {"proxy": {"IPAddress": ""}}},
        "Mounts": montagens or [],
    }


ROTULO_OK = {"com.docker.compose.project": "meu", "org.opencontainers.image.version": "1.2.3",
             "traefik.http.routers.meuapp.rule": "Host(`meuapp.exemplo.com`)"}
STATS = {"cpu_stats": {"cpu_usage": {"total_usage": 2000}, "system_cpu_usage": 10000},
         "precpu_stats": {"cpu_usage": {"total_usage": 1000}, "system_cpu_usage": 5000},
         "memory_stats": {"usage": 600, "stats": {"inactive_file": 100}, "limit": 2000}}
MONTAGEM = [{"Type": "volume", "Name": "dados", "Destination": "/data", "RW": True},
            {"Type": "bind", "Source": "/srv/stacks/meu/x", "Destination": "/x", "RW": False}]
VIZINHOS_BASE = [
    {"name": "meuapp", "labels": ROTULO_OK, "status": "running"},
    {"name": "meu-db-1", "labels": {"com.docker.compose.project": "meu", "com.docker.compose.service": "db"}, "status": "exited"},
    {"name": "meu-cache-1", "labels": {"com.docker.compose.project": "meu", "com.docker.compose.service": "cache"}, "status": "running"},
]

casos_entrada = [
    ("container ausente, com rota", {"nome": "meuapp", "ausente": True, "rotas": [{"name": "meuapp", "ok": True, "http_code": 200}]}),
    ("rodando com leitura completa", {"nome": "meuapp", "inspect": inspect(labels=ROTULO_OK, montagens=MONTAGEM, redes={"proxy": {"IPAddress": ""}, "interna": {"IPAddress": ""}}, health="healthy"),
                                      "stats": STATS, "logs": "\x1b[31mERROR\x1b[0m falhou ao ler\nok\nfatal: sem permissão\n", "vizinhos": VIZINHOS_BASE,
                                      "rotas": [{"name": "meuapp", "ok": False, "http_code": 502}], "atualizacao": True}),
    ("parado com código 0 (tarefa)", {"nome": "meuapp", "inspect": inspect(status="exited", exit_code=0, politica="no", labels=ROTULO_OK), "logs": "pronto\n"}),
    ("parado com código 2 e política always", {"nome": "meuapp", "inspect": inspect(status="exited", exit_code=2, politica="always", restart_count=5, labels=ROTULO_OK), "logs": "panic: boom\n"}),
    ("sem rede e sem domínio no rótulo", {"nome": "meuapp", "inspect": inspect(redes={}, labels={"traefik.http.routers.k.rule": "Host(`komodo.`)"}), "stats": STATS}),
    ("stats sem leitura", {"nome": "meuapp", "inspect": inspect(labels=ROTULO_OK), "stats_falha": True, "logs": ""}),
    ("porta ExposedPorts só udp e sem tcp", {"nome": "meuapp", "inspect": inspect(portas=("53/udp", "8080/tcp"), labels={}), "stats": STATS, "logs": "ok\n"}),
]

casos = []
for titulo, e in casos_entrada:
    if e.get("ausente"):
        cliente = Cliente([])
        facts = ad.gather(cliente, e["nome"], e.get("rotas") or [], False)
        entrada = {"nome": e["nome"], "ausente": True, "rotas": e.get("rotas") or [], "atualizacao": False}
    else:
        principal = Container(e["nome"], e["inspect"], stats=e.get("stats"), stats_falha=e.get("stats_falha", False), logs=e.get("logs", ""))
        vizinhos = e.get("vizinhos") or []
        outros = [Container(v["name"], {"State": {"Status": v["status"]}, "Config": {"Labels": v["labels"]}}) for v in vizinhos if v["name"] != e["nome"]]
        cliente = Cliente([principal] + outros)
        facts = ad.gather(cliente, e["nome"], e.get("rotas") or [], e.get("atualizacao", False))
        entrada = {"nome": e["nome"], "ausente": False, "inspect": e["inspect"], "stats": e.get("stats"),
                   "stats_falha": e.get("stats_falha", False), "logs": e.get("logs", ""),
                   "projeto": [{"name": v["name"], "labels": v["labels"], "status": v["status"]} for v in vizinhos],
                   "rotas": e.get("rotas") or [], "atualizacao": e.get("atualizacao", False)}
    casos.append({"titulo": titulo, "entrada": entrada, "resultado": facts})

destino = raiz / "tests" / "fixtures" / "app_diagnostico_leitura_casos.json"
destino.write_text(json.dumps({"casos": casos}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("fixture gravada:", destino, len(casos), "casos")
