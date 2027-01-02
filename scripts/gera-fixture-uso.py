"""Gera as fixtures do /usage do app (app/app_control.py), com containers e stats falsos.
- tests/fixtures/app_uso_estado_casos.json: containers do app, estado e restarts (usage sem leitura).
- tests/fixtures/app_uso_stats_casos.json: usage_from_stats por leitura e usage completo com leituras falsas.
Sem Docker. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys

raiz = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(raiz / "app"))
import app_control  # noqa: E402
import docker  # noqa: E402

FIX = raiz / "tests" / "fixtures"


class Container:
    def __init__(self, nome, status, attrs, stats=None, erro_stats=None):
        self.name = nome
        self.status = status
        self.attrs = attrs
        self.labels = (attrs.get("Config") or {}).get("Labels") or {}
        self._stats = stats
        self._erro = erro_stats

    def stats(self, stream=False):
        if self._erro:
            raise self._erro
        return self._stats


class Lista:
    def __init__(self, cs):
        self._cs = cs

    def list(self, all=True, filters=None):
        chave, valor = filters["label"].split("=", 1)
        return [c for c in self._cs if c.labels.get(chave) == valor]

    def get(self, nome):
        for c in self._cs:
            if c.name == nome:
                return c
        raise docker.errors.NotFound("nao achou")


class Cliente:
    def __init__(self, cs):
        self.containers = Lista(cs)


def attrs(estado="running", reinicios=0, iniciado="2026-12-31T10:00:00.000000000Z", labels=None):
    return {"State": {"Status": estado, "StartedAt": iniciado}, "RestartCount": reinicios,
            "Config": {"Labels": labels or {}}}


PROJ = {"com.docker.compose.project": "meu"}
STATS_A = {"cpu_stats": {"cpu_usage": {"total_usage": 3000}, "system_cpu_usage": 20000},
           "precpu_stats": {"cpu_usage": {"total_usage": 1000}, "system_cpu_usage": 10000},
           "memory_stats": {"usage": 800, "stats": {"inactive_file": 200}},
           "networks": {"eth0": {"rx_bytes": 1200, "tx_bytes": 300}, "eth1": {"rx_bytes": 50, "tx_bytes": 7}}}
STATS_B = {"cpu_stats": {"cpu_usage": {"total_usage": 9000}, "system_cpu_usage": 30000},
           "precpu_stats": {"cpu_usage": {"total_usage": 8000}, "system_cpu_usage": 25000},
           "memory_stats": {"usage": 4096, "stats": {"total_inactive_file": 1024}},
           "networks": {"eth0": {"rx_bytes": 99, "tx_bytes": 1}}}
STATS_OCIOSO = {"cpu_stats": {"cpu_usage": {"total_usage": 500}, "system_cpu_usage": 90000},
                "precpu_stats": {"cpu_usage": {"total_usage": 500}, "system_cpu_usage": 80000},
                "memory_stats": {"usage": 10, "stats": {}}}
STATS_SEM_REDE = {"cpu_stats": {}, "precpu_stats": {}, "memory_stats": {"usage": 5000, "stats": {"inactive_file": 9000}}}

# ----- parte 1: estado e restarts (usage sem leitura: os stats falham como OSError) -----
casos_estado = []
def caso_estado(titulo, lista, nome):
    cliente = Cliente(lista)
    try:
        resultado = app_control.usage(cliente, nome)
        erro = None
    except app_control.AppError as exc:
        resultado, erro = None, {"status": exc.status, "detail": str(exc)}
    casos_estado.append({"titulo": titulo, "nome": nome, "containers": [
        {"name": c.name, "status": c.status, "attrs": c.attrs} for c in lista], "resultado": resultado, "erro": erro})

caso_estado("projeto com dois containers, um parado",
            [Container("meuapp", "running", attrs(reinicios=2, labels=PROJ), erro_stats=OSError("sem leitura")),
             Container("meu-db-1", "exited", attrs(estado="exited", reinicios=7, iniciado="0001-01-01T00:00:00Z", labels=PROJ))], "meu")
caso_estado("container solto pelo nome", [Container("solo", "running", attrs(labels={}), erro_stats=OSError("x"))], "solo")
caso_estado("app inexistente", [Container("outro", "running", attrs(labels=PROJ))], "nao-existe")

# ----- parte 2: usage_from_stats e usage completo com leituras falsas -----
casos_stats = []
for titulo, s in [("leitura com CPU e cache", STATS_A), ("cache total_inactive_file", STATS_B),
                  ("sistema sem variação de CPU", STATS_OCIOSO), ("leitura sem cpu_stats", STATS_SEM_REDE)]:
    casos_stats.append({"titulo": titulo, "stats": s, "resultado": app_control.usage_from_stats(s)})

casos_completos = []
cs = [Container("meuapp", "running", attrs(labels=PROJ), stats=STATS_A),
      Container("meu-db-1", "running", attrs(labels=PROJ), stats=STATS_B),
      Container("meu-parado-1", "exited", attrs(estado="exited", labels=PROJ))]
casos_completos.append({"titulo": "dois rodando e um parado", "nome": "meu",
                        "containers": [{"name": c.name, "status": c.status, "attrs": c.attrs,
                                        "stats": c._stats} for c in cs],
                        "resultado": app_control.usage(Cliente(cs), "meu")})
cs2 = [Container("solo", "exited", attrs(estado="exited", labels={}))]
casos_completos.append({"titulo": "só um parado, sem leitura", "nome": "solo",
                        "containers": [{"name": c.name, "status": c.status, "attrs": c.attrs, "stats": None} for c in cs2],
                        "resultado": app_control.usage(Cliente(cs2), "solo")})

(FIX / "app_uso_estado_casos.json").write_text(json.dumps({"casos": casos_estado}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(FIX / "app_uso_stats_casos.json").write_text(json.dumps({"stats": casos_stats, "completos": casos_completos}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("estado:", len(casos_estado), "casos; stats:", len(casos_stats), "e", len(casos_completos), "completos")
