"""Gera tests/fixtures/alertas_regras_casos.json a partir das funções puras de app/alerts.py.

Rode de novo só quando a regra mudar de propósito. O fixture é lido pelo teste Python
(tests/test_alertas_regras_parity.py) e pelo Rust (backend-rs/src/alertas.rs).
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402

AGORA = 1_767_100_000.0  # 2025-12-30 ~ meio-dia UTC; valor fixo para o fixture


def disco(nome, serial="", state="ok", healthy=True, **extra):
    return {"name": nome, "serial": serial, "state": state, "healthy": healthy, **extra}


def container(name, status="running", project="avulso", health=None, finished=False):
    return {"name": name, "status": status, "project": project, "health": health, "finished": finished}


CASOS = []


def caso(nome, funcao, entrada, esperado_fn=None):
    CASOS.append({"nome": nome, "funcao": funcao, "entrada": entrada})


LIMITES = {"disk": 85, "memory": 90, "temp": 80}
caso("host sem problema", "host", {"metrics": {"mem_total_gb": 16, "mem_used_gb": 4, "temp_c": 50},
     "volumes": [{"device": "sda1", "mount": "/", "percent": 40}], "limits": LIMITES})
caso("host disco, memória e temperatura", "host", {"metrics": {"mem_total_gb": 16, "mem_used_gb": 15.2, "temp_c": 82.5},
     "volumes": [{"device": "sda1", "mount": "/", "percent": 91}, {"device": "sdb1", "mount": "/dados", "percent": 85}], "limits": LIMITES})
caso("host memória com meio arredondado para par", "host", {"metrics": {"mem_total_gb": 200, "mem_used_gb": 89, "temp_c": None},
     "volumes": [], "limits": {"disk": 85, "memory": 40, "temp": 80}})
caso("host sem memória total", "host", {"metrics": {"mem_total_gb": 0, "mem_used_gb": 0, "temp_c": None},
     "volumes": [], "limits": LIMITES})
caso("apps: parado, criado, saudável e finalizado", "apps", {"containers": [
     container("web", "exited", "blog"), container("blog-db", "running", "blog", "unhealthy"),
     container("job", "exited", "avulso", finished=True), container("api", "paused", "vikunja"),
     container("sozinho", "created", "avulso"), container("ok", "running", "avulso", "healthy")]})
caso("apps: vários containers de um projeto viram um alerta", "apps", {"containers": [
     container("x-app", "dead", "x"), container("x-cache", "restarting", "x"), container("x", "removing", "x")]})
caso("serviços: fora do ar e app já com problema", "servicos", {
     "routes": [{"name": "nextcloud", "host": "nc.exemplo.lan", "ok": False},
                {"name": "wiki", "host": "wiki.exemplo.lan", "ok": False},
                {"name": "vaultwarden", "host": "vw.exemplo.lan", "ok": True}],
     "broken": ["wiki"]})
caso("smart: falha prevista agora", "smart_conditions", {"disks": [
     disco("sda", serial="ABC1", healthy=False)], "log": [], "now": AGORA})
caso("smart: piora nas últimas 24 horas", "smart_conditions", {"disks": [
     disco("sdb", healthy=True)], "log": [
     {"disk": "sdb", "worse": True, "ts": AGORA - 3600, "text": "setores realocados subiram de 0 para 8"}], "now": AGORA})
caso("smart: piora antiga e sem falha não vira alerta", "smart_conditions", {"disks": [
     disco("sdc", serial="S9", healthy=True), disco("sdd", healthy=None)], "log": [
     {"disk": "S9", "worse": True, "ts": AGORA - 90000, "text": "erros de mídia subiram de 1 para 2"}], "now": AGORA})
caso("smart: leitura sem veredito", "smart_reading", {"disk": disco("sde", state="error", healthy=True)})
caso("smart: leitura com contadores", "smart_reading", {"disk": disco("sdf", healthy=True, reallocated=3, pending=None, media_errors=0)})
caso("smart: mudança de saudável para falha", "smart_changes", {"before": {"healthy": True, "reallocated": 0},
     "after": {"healthy": False, "reallocated": 2}})
caso("smart: primeira leitura já com falha", "smart_changes", {"before": None, "after": {"healthy": False}})
caso("smart: volta a saudável e contador cai (sem piora)", "smart_changes", {"before": {"healthy": False, "pending": 5},
     "after": {"healthy": True, "pending": 2}})
caso("silêncio: desligado", "is_quiet", {"quiet": {"enabled": False, "start": "22:00", "end": "07:00", "timezone": "UTC"}, "now": AGORA})
caso("silêncio: janela que cruza a meia-noite", "is_quiet", {"quiet": {"enabled": True, "start": "22:00", "end": "07:00", "timezone": "America/Sao_Paulo"}, "now": 1_767_144_000.0})
caso("silêncio: janela no mesmo dia", "is_quiet", {"quiet": {"enabled": True, "start": "09:00", "end": "17:00", "timezone": "UTC"}, "now": 1_767_100_000.0})
caso("silenciado: sem fim", "is_muted", {"muted": {"web": 0}, "app": "web", "now": AGORA})
caso("silenciado: até depois", "is_muted", {"muted": {"web": AGORA + 60}, "app": "web", "now": AGORA})
caso("silenciado: já passou", "is_muted", {"muted": {"web": AGORA - 1}, "app": "web", "now": AGORA})
caso("silenciado: sem app não silencia", "is_muted", {"muted": {"": 0}, "app": "", "now": AGORA})


def rodar(c):
    e, f = c["entrada"], c["funcao"]
    if f == "host":
        return alerts.host_conditions(e["metrics"], e["volumes"], e["limits"])
    if f == "apps":
        return alerts.app_conditions(e["containers"])
    if f == "servicos":
        return alerts.service_conditions(e["routes"], set(e["broken"]))
    if f == "smart_conditions":
        return alerts.smart_conditions(e["disks"], e["log"], e["now"])
    if f == "smart_reading":
        return alerts.smart_reading(e["disk"])
    if f == "smart_changes":
        mudancas, piorou = alerts.smart_changes(e["before"], e["after"])
        return {"mudancas": mudancas, "piorou": piorou}
    if f == "is_quiet":
        return alerts.is_quiet(e["quiet"], e["now"])
    if f == "is_muted":
        return alerts.is_muted(e["muted"], e["app"], e["now"])
    raise ValueError(f)


for c in CASOS:
    c["esperado"] = rodar(c)

saida = RAIZ / "tests" / "fixtures" / "alertas_regras_casos.json"
saida.write_text(json.dumps(CASOS, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{len(CASOS)} casos em {saida}")
