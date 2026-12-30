"""Gera tests/fixtures/entradas_laco_casos.json: entradas brutas de 600 rodadas, com falhas e vazios.

Cada rodada traz o que as fontes devolveriam no minuto: métricas do host, volumes com uso, containers,
rotas, pausas do backup, estado dos backups, discos do SMART e as configurações de alerta. Não traz condições:
quem compõe são os dois lados (PR seguinte), e a comparação é de envios.

Os modos de falha e vazio são deliberados: a lista do Docker que falha, a checagem de rota que falha, a
temperatura ilegível, o disco ainda carregando, o SMART vazio e em standby, o arquivo de backup ausente ou
corrompido, e uma operação de backup que pausa apps.
"""
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
T0 = 1_767_139_200.0
RODADAS = 600
LIMITES = {"disk": 90, "memory": 90, "temp": 80}
CONFIG = {
    "enabled": {"disk": True, "memory": True, "temp": True, "app": True, "service": True, "smart": True, "backup": True},
    "muted": {},
    "limits": LIMITES,
    "quiet": {"enabled": True, "start": "00:30", "end": "00:45", "timezone": "UTC"},
    "wait_minutes": 3,
    "repeat_hours": 6,
}
CONFIG_MUDA = {**CONFIG, "enabled": {**CONFIG["enabled"], "service": False}, "muted": {"web": T0 + 60 * 400}}

VOLUMES_BASE = [{"device": "sda", "mount": "/", "percent": 40}, {"device": "sdb", "mount": "/dados", "percent": 60}]


def metricas(m):
    base = {"mem_total_gb": 16.0, "mem_used_gb": 6.0, "temp_c": 55.0, "sampled_at": T0 + 60 * m,
            "disks_loading": False, "disks_error": False}
    if 20 <= m <= 30:
        base["mem_used_gb"] = 15.2  # 95%
    if 100 <= m <= 110:
        base["temp_c"] = 82.5
    if 400 <= m <= 410:
        base["temp_c"] = None
        base["sampled_at"] = None  # temperatura ilegível nesta rodada
    if 90 <= m <= 95:
        base["disks_loading"] = True
    if 300 <= m <= 305:
        base["disks_error"] = True
    return base


def volumes(m):
    v = [dict(x) for x in VOLUMES_BASE]
    if 0 <= m <= 4 or 40 <= m <= 47:
        v[0]["percent"] = 91  # disco acima do limite
    if 480 <= m <= 490:
        v[1]["percent"] = 95
    return v


def containers(m):
    lista = [
        {"name": "web", "project": "stack", "status": "running", "health": "healthy", "finished": False},
        {"name": "db", "project": "stack", "status": "running", "health": "healthy", "finished": False},
        {"name": "api", "project": "avulso", "status": "running", "health": None, "finished": False},
    ]
    if 5 <= m <= 7:
        lista[0]["status"] = "exited"
    if 60 <= m <= 62:
        lista[1]["health"] = "unhealthy"
    if 150 <= m <= 152:
        lista[2]["status"] = "exited"
        lista[2]["finished"] = True  # terminou sozinho: não é problema
    if 250 <= m <= 270:
        return {"containers": [], "error": "Docker indisponível"}  # a lista falha e fica vazia
    return {"containers": lista, "error": None}


def rotas(m):
    base = [
        {"name": "web", "host": "web.lan", "ok": True},
        {"name": "api", "host": "api.lan", "ok": True},
        {"name": "wiki", "host": "wiki.lan", "ok": True},
    ]
    if 200 <= m <= 203:
        base[2]["ok"] = False
    if 280 <= m <= 281:
        base[0]["ok"] = False  # web fora do ar, mas o app já está com problema: não alerta de novo
    if 310 <= m <= 320:
        return {"routes": [], "error": "Traefik não respondeu"}
    return {"routes": base, "error": None}


def pausados(m):
    if 330 <= m <= 340:
        return ["wiki", "db"]
    return []


def backup_estado(m):
    if m < 60:
        return None  # arquivo ainda não existe
    if 355 <= m <= 360:
        return "{não é json"  # arquivo corrompido
    if m == 365:
        return json.dumps({"apps": {"wiki": {"frequency": "daily", "last": {"state": "failed", "message": "disco cheio"}}}})
    return json.dumps({"apps": {"wiki": {"frequency": "daily", "last": {"state": "ok", "message": ""}}}})


def smart(m):
    disco_a = {"name": "sda", "serial": "A1", "state": "ok", "healthy": True,
               "reallocated": 0, "pending": 0, "uncorrectable": 0, "media_errors": 0}
    disco_b = {"name": "sdb", "serial": "B2", "state": "ok", "healthy": True,
               "reallocated": 0, "pending": 0, "uncorrectable": 0, "media_errors": 0}
    if 10 <= m <= 20:
        disco_b["healthy"] = False
    if 430 <= m <= 440:
        return []  # nenhuma leitura do SMART ainda
    if 450 <= m <= 455:
        disco_a.update({"state": "standby", "healthy": None})
    if 470 <= m <= 472:
        disco_b.update({"reallocated": 4})
    return [disco_a, disco_b]


def configuracao(m):
    return CONFIG_MUDA if 380 <= m <= 420 else CONFIG


def rodadas():
    return [{
        "minuto": m,
        "agora": T0 + 60 * m,
        "metricas": metricas(m),
        "volumes": volumes(m),
        "containers": containers(m),
        "rotas": rotas(m),
        "pausados": pausados(m),
        "backup_estado": backup_estado(m),
        "smart": smart(m),
        "configuracao": configuracao(m),
    } for m in range(RODADAS)]


if __name__ == "__main__":
    destino = RAIZ / "tests" / "fixtures" / "entradas_laco_casos.json"
    destino.write_text(json.dumps({"t0": T0, "rodadas": rodadas()}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{RODADAS} rodadas em {destino}")
