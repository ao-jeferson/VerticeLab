"""Alertas do painel: quando algo vira aviso, quando silencia e quando já foi avisado.

O main.py lê as condições do momento e entrega a lista aqui. Uma condição é
{"key", "kind", "app", "text"}; a chave é a mesma enquanto o problema for o mesmo.
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

SETTINGS_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "alerts.json"
KINDS = ("disk", "memory", "temp", "app", "service", "smart", "backup")
HOUR = 3600

DEFAULTS = {
    "limits": {"disk": 85, "memory": 90, "temp": 80},
    "enabled": {kind: True for kind in KINDS},
    "wait_minutes": 3,
    "repeat_hours": 6,
    "quiet": {"enabled": False, "start": "22:00", "end": "07:00", "timezone": "UTC"},
    "muted": {},  # app -> instante em que o silêncio acaba; 0 é sem fim
}
RANGES = {"disk": (50, 99), "memory": (50, 99), "temp": (40, 110)}


class Settings:
    def __init__(self, path: Path = SETTINGS_FILE):
        self._path, self._lock = path, threading.Lock()

    def read(self) -> dict:
        try:
            stored = json.loads(self._path.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            stored = {}
        merged = {}
        for key, default in DEFAULTS.items():
            value = stored.get(key, default)
            merged[key] = {**default, **value} if isinstance(default, dict) else value
        return merged

    def _write(self, values: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self._path)

    def update(self, changes: dict) -> dict:
        """Muda só o que veio. ValueError explica o que está errado."""
        with self._lock:
            values = self.read()
            for key in ("limits", "enabled", "quiet"):
                values[key].update(changes.get(key) or {})
            for key in ("wait_minutes", "repeat_hours"):
                if changes.get(key) is not None:
                    values[key] = changes[key]
            _validate(values)
            self._write(values)
            return values

    def mute(self, app: str, until: Optional[float]) -> dict:
        """until None volta a avisar, 0 silencia sem prazo."""
        with self._lock:
            values = self.read()
            values["muted"].pop(app, None)
            if until is not None:
                values["muted"][app] = until
            self._write(values)
            return values

    def clear(self) -> None:
        self._path.unlink(missing_ok=True)


def _validate(values: dict) -> None:
    for kind, (low, high) in RANGES.items():
        if not low <= values["limits"][kind] <= high:
            raise ValueError(f"O limite precisa ficar entre {low} e {high}.")
    if not 0 <= values["wait_minutes"] <= 60:
        raise ValueError("A espera vai de 0 a 60 minutos.")
    if not 0 <= values["repeat_hours"] <= 168:
        raise ValueError("O intervalo para repetir vai de 0 a 168 horas.")
    quiet = values["quiet"]
    try:
        for edge in ("start", "end"):
            quiet[edge] = datetime.strptime(quiet[edge], "%H:%M").strftime("%H:%M")
        ZoneInfo(quiet["timezone"])
    except (ValueError, OSError, KeyError):
        raise ValueError("Horário de silêncio inválido.")
    if quiet["enabled"] and quiet["start"] == quiet["end"]:
        raise ValueError("O início e o fim do silêncio precisam ser diferentes.")


def is_quiet(quiet: dict, now: float) -> bool:
    if not quiet["enabled"]:
        return False
    clock = datetime.fromtimestamp(now, ZoneInfo(quiet["timezone"])).strftime("%H:%M")
    start, end = quiet["start"], quiet["end"]
    return start <= clock < end if start < end else clock >= start or clock < end


def is_muted(muted: dict, app: str, now: float) -> bool:
    until = muted.get(app) if app else None
    return until is not None and (until == 0 or until > now)


class Tracker:
    """Acompanha cada condição entre as leituras.

    Vira alerta quando continua lá depois da espera, e só termina depois de sumir pelo mesmo
    tempo. Assim, um app que cai e volta a toda hora é um alerta só, e não dezenas.
    """

    def __init__(self, store, now: float):
        self._store = store
        # chave -> {since, seen, alert, id, sent}. alert: já passou da espera. sent: quando foi enviado.
        # id: linha no histórico; fica None enquanto não der para gravar.
        # hidden: excluído por alguém; não aparece nem avisa até o problema acabar e voltar.
        # seen começa agora: o tempo com o painel desligado não conta como problema resolvido.
        self._open = {a["key"]: {"since": a["started"], "seen": now, "alert": True, "id": a["id"], "sent": a["notified"], "hidden": bool(a["hidden"])}
                      for a in store.open_alerts()}
        self._last_sent: dict[str, float] = {}  # para o intervalo entre repetições, se não der para gravar

    def _save(self, write, *args):
        """O aviso não depende do registro: com o disco cheio, ele precisa sair assim mesmo."""
        try:
            return write(*args)
        except sqlite3.Error as exc:
            print(f"[alertas] não gravou no histórico: {exc}", flush=True)

    def step(self, conditions: list[dict], settings: dict, now: float, unread: tuple[str, ...] = ()) -> list[dict]:
        """Registra o que mudou e devolve os alertas a enviar agora. Quem envia chama mark_sent. unread: tipos que não deu para ler."""
        wait = settings["wait_minutes"] * 60
        current = {c["key"]: c for c in conditions}
        for key, c in current.items():
            item = self._open.setdefault(key, {"since": now, "seen": now, "alert": False, "id": None, "sent": None, "hidden": False})
            item["seen"] = now
            item["alert"] = item["alert"] or now - item["since"] >= wait or c["kind"] in ("smart", "backup")
            if item["id"] is not None:
                self._save(self._store.update_alert, item["id"], c["text"])
            elif item["alert"]:
                item["id"] = self._save(self._store.open_alert, c, item["since"])
                if item["id"] is not None and item["sent"]:
                    self._save(self._store.mark_notified, item["id"], item["sent"])
                if item["id"] is not None and item["hidden"]:
                    self._save(self._store.hide_alerts, [item["id"]])
        for key, item in list(self._open.items()):
            if key.split(":")[0] in unread:
                item["seen"] = now
            elif key not in current and now - item["seen"] >= wait:
                if item["id"] is not None:
                    self._save(self._store.close_alert, item["id"], item["seen"])
                del self._open[key]

        if is_quiet(settings["quiet"], now):
            return []  # O que ainda estiver aberto quando o silêncio acabar é enviado na hora.
        send = []
        for key, c in current.items():
            if not self._open[key]["alert"] or self._open[key]["sent"] or self._open[key]["hidden"]:
                continue
            last = max(self._last_sent.get(key, 0), self._store.last_notified(key) or 0)
            if last and now - last < settings["repeat_hours"] * HOUR:
                continue
            send.append(c)
        return send

    def mark_sent(self, sent: list[dict], now: float) -> None:
        for c in sent:
            item = self._open[c["key"]]
            item["sent"] = self._last_sent[c["key"]] = now
            if item["id"] is not None:
                self._save(self._store.mark_notified, item["id"], now)

    def delete(self, keys: list[str], ids: list[int], everything: bool = False) -> None:
        """Exclui alertas, pela chave (os de agora) ou pela linha do histórico."""
        rows = set(ids)
        for key, item in list(self._open.items()):
            if everything or key in keys or item["id"] in rows:
                item["hidden"] = True
                if item["id"] is not None:
                    rows.add(item["id"])
        self._store.hide_alerts(None if everything else sorted(rows))

    def hidden(self, key: str) -> bool:
        return bool(self._open.get(key, {}).get("hidden"))

    def since(self, key: str) -> Optional[float]:
        item = self._open.get(key)
        return item["since"] if item else None


# ---------- condições ----------

def host_conditions(metrics: dict, volumes: list[dict], limits: dict) -> list[dict]:
    found = [
        {"key": f"disk:{v['device']}:{v['mount']}", "kind": "disk", "app": "",
         "text": f"Disco {v['device']} em {v['percent']}% de uso ({v['mount']})"}
        for v in volumes if v["percent"] > limits["disk"]
    ]
    if metrics["mem_total_gb"]:
        memory = round(100 * metrics["mem_used_gb"] / metrics["mem_total_gb"])
        if memory > limits["memory"]:
            found.append({"key": "memory:", "kind": "memory", "app": "", "text": f"Memória em {memory}% de uso"})
    temp = metrics["temp_c"]
    if temp is not None and temp > limits["temp"]:
        found.append({"key": "temp:", "kind": "temp", "app": "", "text": f"Processador a {temp:g} °C".replace(".", ",")})
    return found


STATUS = {"exited": "parado", "created": "criado, mas não iniciado", "paused": "pausado",
          "restarting": "reiniciando sem parar", "dead": "com falha", "removing": "sendo removido"}


def app_conditions(containers: list[dict]) -> list[dict]:
    """Um alerta por app, mesmo com vários containers com problema."""
    apps: dict[str, list[str]] = {}
    for c in containers:
        if c["status"] != "running":
            if c.get("finished"):
                continue
            problem = STATUS.get(c["status"], c["status"])
        elif c.get("health") == "unhealthy":
            problem = "sem responder à verificação de saúde"
        else:
            continue
        app = c["name"] if c["project"] in ("avulso", "") else c["project"]
        apps.setdefault(app, []).append(problem if c["name"] == app else f"{c['name']} {problem}")
    return [{"key": f"app:{app}", "kind": "app", "app": app, "text": f"{app}: {', '.join(problems)}"}
            for app, problems in sorted(apps.items())]


def service_conditions(routes: list[dict], broken_apps: set[str]) -> list[dict]:
    """Endereços fora do ar. Se o app já está com problema, o endereço cair é consequência."""
    return [{"key": f"service:{r['name']}", "kind": "service", "app": r["name"],
             "text": f"{r['name']} não responde em {r['host']}"}
            for r in routes if not r.get("ok") and r["name"] not in broken_apps]


# ---------- SMART ----------

COUNTERS = {"reallocated": "setores realocados", "pending": "setores pendentes",
            "uncorrectable": "setores sem correção", "media_errors": "erros de mídia"}


def disk_id(disk: dict) -> str:
    """O número de série acompanha o disco mesmo que o nome (sda, sdb) mude."""
    return disk.get("serial") or disk["name"]


def smart_reading(disk: dict) -> Optional[dict]:
    """O que vale comparar entre leituras. None quando o disco não deu veredito agora."""
    if disk.get("state") != "ok" or disk.get("healthy") is None:
        return None
    return {"healthy": disk["healthy"], **{k: disk[k] for k in COUNTERS if disk.get(k) is not None}}


def smart_changes(before: Optional[dict], after: dict) -> tuple[list[str], bool]:
    """(mudanças desde a última leitura em texto, se alguma é piora)."""
    changes, worse = [], False
    if not after["healthy"] and (before is None or before["healthy"]):
        changes.append("o SMART passou a prever falha" if before else "o SMART prevê falha")
        worse = True
    elif after["healthy"] and before is not None and not before["healthy"]:
        changes.append("o SMART voltou a indicar disco saudável")
    for key, label in COUNTERS.items():
        old, new = (before or {}).get(key), after.get(key)
        if old is not None and new is not None and new > old:
            changes.append(f"{label} subiram de {old} para {new}")
            worse = True
    return changes, worse


def smart_save(store, disks: list[dict], now: float) -> bool:
    """Grava no histórico o que mudou em cada disco com leitura. False se alguma gravação falhou."""
    saved = True
    for disk in disks:
        reading = smart_reading(disk)
        if not reading:
            continue
        key = disk_id(disk)
        before = store.smart_last(key)
        if reading != before:
            changes, worse = smart_changes(before, reading)
            try:
                store.save_smart(key, reading, "; ".join(changes), worse, now)
            except sqlite3.Error as exc:
                print(f"[historico] não gravou o SMART: {exc}", flush=True)
                saved = False
    return saved


def smart_readable(disks: list[dict]) -> bool:
    """Todos os discos deram leitura: nenhum em standby nem com erro. Lista vazia não conta."""
    return bool(disks) and not any(d["state"] in ("standby", "error") for d in disks)


def compose(entrada: dict, store, alertas_backup: list[dict], now: float, fresh: bool) -> tuple[list[dict], tuple[str, ...], bool]:
    """Junta as fontes de uma leitura, como main._alert_conditions: (condições, tipos não lidos, se gravou o SMART).

    fresh: o SMART desta leitura é novo, então grava no histórico. A nova tentativa e o controle de tempo ficam no chamador.
    """
    cfg = entrada["configuracao"]
    unread = []
    m = entrada["metricas"]
    if m["disks_loading"] or m["disks_error"]:
        unread.append("disk")
    if m["sampled_at"] is None:
        unread.append("temp")
    found = host_conditions(m, entrada["volumes"], cfg["limits"])
    containers = entrada["containers"]
    if containers.get("error"):
        unread.append("app")
    paused = set(entrada["pausados"])
    apps = [a for a in app_conditions(containers["containers"]) if a["app"] not in paused]
    routes = entrada["rotas"]
    if routes.get("error"):
        unread.append("service")
    found += apps + service_conditions(routes["routes"], {a["app"] for a in apps} | paused) + alertas_backup
    disks = entrada["smart"]
    saved = smart_save(store, disks, now) if fresh else True
    smart = smart_conditions(disks, store.smart_log(), now)
    if not smart_readable(disks):
        unread.append("smart")
    found += smart
    found = [c for c in found if cfg["enabled"][c["kind"]] and not is_muted(cfg["muted"], c["app"], now)]
    return found, tuple(unread), saved


def smart_step(store, disks: list[dict], now: float) -> tuple[list[dict], bool, bool]:
    """Grava o que mudou e devolve (condições, se todos deram leitura, se gravou tudo)."""
    saved = smart_save(store, disks, now)
    return smart_conditions(disks, store.smart_log(), now), smart_readable(disks), saved


def smart_conditions(disks: list[dict], log: list[dict], now: float) -> list[dict]:
    """Falha prevista agora ou piora nas últimas 24 horas. log: mudanças, da mais nova para a mais antiga."""
    found = []
    for disk in disks:
        worse = next((e for e in log if e["disk"] == disk_id(disk) and e["worse"] and now - e["ts"] < 24 * HOUR), None)
        if disk.get("healthy") is False:
            text = f"Disco {disk['name']}: o SMART prevê falha. Faça backup e planeje a troca"
        elif worse:
            text = f"Disco {disk['name']}: {worse['text']} nas últimas 24 horas"
        else:
            continue
        found.append({"key": f"smart:{disk_id(disk)}", "kind": "smart", "app": "", "text": text})
    return found


def smart_with_changes(disks: list[dict], log: list[dict], iso) -> list[dict]:
    """Discos do SMART com as mudanças gravadas de cada um, as 10 mais recentes, no formato da tela.

    `log` vem do mais recente para o mais antigo; `iso` formata o instante (history.iso).
    """
    return [
        {**d, "changes": [{"time": iso(e["ts"]), "text": e["text"], "worse": bool(e["worse"])}
                          for e in log if e["disk"] == disk_id(d)][:10]}
        for d in disks
    ]
