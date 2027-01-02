"""Atualização dos apps: avisa de versão nova, faz backup, troca a imagem no Git e volta sozinha se o app não subir.

A imagem nova vai para o Git com o digest (nome:tag@sha256…). Assim o commit diz exatamente o que roda,
e voltar traz a imagem de antes mesmo quando a tag, como latest, já aponta para outra.

Usa a fila do app_backup: uma operação por vez no servidor. O que está em andamento fica no disco:
se o painel cair no meio, ele confere o app ao voltar e desfaz a troca se preciso.
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

import docker

import app_backup
import app_folders
import image_ref
import kopia
import registry

STATE_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "app-updates.json"
CHECK_EVERY = 12 * 3600
# Migração de banco na primeira subida pode levar minutos.
UP_TIMEOUT = 900
STABLE_FOR = 30
ANSWER_TIMEOUT = 180
# A atualização automática só começa perto do horário escolhido, nunca no meio do dia porque o servidor ligou.
AUTO_WINDOW = 4 * 3600
GIB = 1024**3


class UpdateError(RuntimeError):
    """Nada mudou no app."""


class Git(Protocol):
    """O que o painel faz no repositório de apps e no Komodo. Fica no main."""

    def images(self) -> dict[str, dict[str, str]]:
        """Imagem de cada serviço de cada app do repositório."""

    def publish(self, app: str, old: dict[str, str], new: dict[str, str], actor: str, ready: Callable[[str], None]) -> tuple[str, str]:
        """Grava a versão em uso e a nova no Git e pede o deploy. Chama ready com o commit da versão em uso antes
        de enviar. Devolve o id do deploy e o problema, ou vazio. Levanta UpdateError se nada foi enviado."""

    def go_back(self, app: str, commit: str, actor: str) -> str:
        """Põe no ar a versão do commit e espera. Devolve o problema, ou vazio."""

    def wait(self, update_id: str) -> str:
        """Espera o deploy. Devolve o problema, ou vazio."""

    def answers(self, app: str) -> bool:
        """O endereço do app responde."""


_git: Git
_log: Callable[[str, str], None] = lambda action, text: None
_lock = threading.RLock()


# ---------- estado ----------

def _load() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    state.setdefault("apps", {})
    state.setdefault("running", None)
    return state


def _update(change: Callable[[dict], None]) -> None:
    with _lock:
        state = _load()
        change(state)
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(state, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        tmp.replace(STATE_FILE)


def _update_app(app: str, **values) -> None:
    _update(lambda s: s["apps"].setdefault(app, {}).update(values))


# ---------- procurar versão nova ----------

def _search(reg: registry.Registry, service: str, ref: str, running: str, arch: str) -> dict:
    """Situação da imagem de um serviço. minor e major são {tag, digest, version, size} ou None."""
    image = image_ref.parse(ref)
    current = image_ref.parse(running) if running else {"digest": ""}
    found = {"service": service, "image": image["name"], "tag": image["tag"], "digest": current["digest"],
             "minor": None, "major": None, "error": ""}
    if "$" in ref:
        return {**found, "error": "a imagem usa uma variável no compose"}
    if not running:
        return {**found, "error": "o serviço não tem container"}
    if not current["digest"]:
        return {**found, "error": "a imagem foi montada neste servidor"}
    try:
        minor, major = registry.newer_tags(image["tag"], reg.tags(ref))
        digest = reg.digest(f"{image['name']}:{minor or image['tag']}")
        if minor or (not registry.is_exact(image["tag"]) and digest != current["digest"]):
            tag = minor or image["tag"]
            found["minor"] = {"tag": tag, "digest": digest, **reg.info(ref, digest, arch)}
        if major and not registry.is_database(ref):
            digest = reg.digest(f"{image['name']}:{major}")
            found["major"] = {"tag": major, "digest": digest, **reg.info(ref, digest, arch)}
    except registry.RegistryError as exc:
        found["error"] = str(exc)
    return found


def check(app: str) -> None:
    """Consulta o registro e guarda o resultado."""
    images = _git.images().get(app)
    if images is None:
        raise LookupError(f"{app} não está no repositório de apps.")
    client = docker.from_env()
    arch = client.version()["Arch"]
    running = app_backup.running_images(app, client.api.containers(all=True))
    before = {s["service"]: s for s in _load()["apps"].get(app, {}).get("services", [])}
    services = []
    with registry.Registry() as reg:
        for service, ref in images.items():
            found = _search(reg, service, ref, running.get(service, ""), arch)
            old = before.get(service)
            # Registro fora do ar não apaga uma versão já encontrada para a mesma imagem.
            if found["error"] and old and (old["digest"], old["tag"]) == (found["digest"], found["tag"]):
                found.update(minor=old["minor"], major=old["major"])
            services.append(found)
    _update_app(app, services=services, checked_at=time.time())


def _target(service: dict, major: bool) -> dict | None:
    return (service["major"] if major else None) or service["minor"]


def _key(service: dict, target: dict) -> str:
    return f"{service['image']}:{target['tag']}@{target['digest']}"


def _pending(saved: dict, major: bool = False) -> dict[str, dict]:
    """Serviços com versão nova: {serviço: destino}."""
    services = saved.get("services", [])
    if major and not any(s["major"] for s in services):
        return {}
    return {s["service"]: _target(s, major) for s in services if _target(s, major)}


def _refs(saved: dict, pending: dict[str, dict]) -> set[str]:
    images = {s["service"]: s for s in saved.get("services", [])}
    return {_key(images[name], target) for name, target in pending.items()}


def _view(saved: dict) -> dict:
    pending, major = _pending(saved), _pending(saved, True)
    ignored = set(saved.get("ignored", []))
    refs = _refs(saved, pending)
    return {
        # Sem versão nova na mesma linha, a próxima versão principal também merece o aviso.
        "available": bool(refs - ignored) or (bool(major) and not refs and bool(_refs(saved, major) - ignored)),
        "ignored": bool(refs or major) and not ((refs or _refs(saved, major)) - ignored),
        "failed_before": bool(refs & set(saved.get("failed", []))),
        "auto": saved.get("auto", False),
        "checked_at": saved.get("checked_at"),
        "last": saved.get("last"),
    }


def overview() -> dict:
    state = _load()
    known = _git.images()
    return {"apps": [{"app": app, **{k: v for k, v in _view(state["apps"].get(app, {})).items() if k in ("available", "auto")}} for app in sorted(known)]}


def detail(app: str) -> dict:
    if app not in _git.images():
        raise LookupError(f"{app} não está no repositório de apps. O painel só atualiza apps que publicou.")
    saved = _load()["apps"].get(app, {})
    if not saved.get("checked_at"):
        check(app)
        saved = _load()["apps"][app]
    client = docker.from_env()
    containers = client.api.containers(all=True)
    return {
        "app": app, **_view(saved), "services": saved.get("services", []),
        "unsafe": app_folders.unsafe_paths(client, app, containers),
        "hour": app_backup.settings()["hour"],
    }


def set_options(app: str, auto: bool | None, ignore: bool | None) -> None:
    if app not in _git.images():
        raise LookupError(f"{app} não está no repositório de apps.")
    if auto is not None:
        # A primeira sai no próximo horário, não no instante em que a pessoa liga.
        _update_app(app, auto=auto, attempted_at=time.time())
    if ignore is not None:
        saved = _load()["apps"].get(app, {})
        refs = _refs(saved, _pending(saved)) | _refs(saved, _pending(saved, True))
        _update_app(app, ignored=sorted(refs) if ignore else [])


# ---------- atualizar ----------

def request(app: str, major: bool, accept_data_loss: bool, actor: str) -> None:
    if app not in _git.images():
        raise LookupError(f"{app} não está no repositório de apps.")
    app_backup.enqueue(app, "update", lambda: _run(app, actor, major, accept_data_loss))


# ---------- atualizar todos de uma vez ----------

def batch_preview() -> dict:
    """Apps com versão nova que o botão Atualizar todos pode levar, com o que muda e o que está em risco. Não muda nada.

    Só versão do mesmo nível: versão principal fica de fora, como no automático. Um app que falhou nesta versão
    aparece marcado e não entra. Dados dentro do container aparecem em `unsafe`: só entram se a pessoa aceitar.
    """
    state = _load()
    rows = []
    for app in sorted(_git.images()):
        saved = state["apps"].get(app, {})
        if not _view(saved)["available"]:
            continue
        row: dict = {"app": app, "changes": [], "unsafe": [], "failed_before": False, "error": ""}
        try:
            d = detail(app)
        except Exception as exc:
            rows.append({**row, "error": _text(exc)})
            continue
        changes = [{"service": s["service"], "from": s["tag"], "to": _target(s, False)["tag"]}
                   for s in d["services"] if _target(s, False)]
        # Só versão principal nova: o botão de lote não leva, como não leva o automático.
        if not changes:
            continue
        row.update(changes=changes, unsafe=d["unsafe"], failed_before=d["failed_before"])
        rows.append(row)
    return {"apps": rows}


def plan_batch(rows: dict[str, dict], confirmed: list[str], accept: list[str]) -> list[str]:
    """Quais apps levar, na ordem do nome. Recusa o que a prévia não mostrou, o que já falhou e o que tem
    dados em risco sem aceite. Só vale o que a pessoa confirmou: apps novos que aparecerem depois ficam de fora."""
    if not confirmed:
        raise ValueError("Escolha pelo menos um app.")
    extra = sorted(set(accept) - set(confirmed))
    if extra:
        raise ValueError(f"{extra[0]} está na lista de dados aceitos, mas não foi confirmado.")
    for app in sorted(set(confirmed)):
        row = rows.get(app)
        if row is None:
            raise ValueError(f"{app} não tem versão nova agora. Atualize a prévia.")
        if row["error"]:
            raise ValueError(f"{app} não pode ser verificado agora: {row['error']}.")
        if row["failed_before"]:
            raise ValueError(f"{app} já falhou nesta versão e o app voltou à anterior. Não entra em lote.")
        if row["unsafe"] and app not in accept:
            raise ValueError(f"{app} tem dados dentro do container. Confirme a perda desses dados para atualizar.")
    return sorted(set(confirmed))


def batch_request(confirmed: list[str], accept: list[str], actor: str) -> list[str]:
    rows = {r["app"]: r for r in batch_preview()["apps"]}
    chosen = plan_batch(rows, confirmed, accept)
    for app in chosen:
        request(app, False, app in accept, actor)
    return chosen


def _result(app: str, state: str, message: str, change: str = "", **values) -> None:
    last = {"state": state, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "message": message, "change": change}
    _update_app(app, last=last, **values)
    title = {"ok": f"{app} atualizado", "refused": f"{app} não foi atualizado", "reverted": f"atualização de {app} desfeita",
             "failed": f"atualização de {app} falhou"}[state]
    _log("atualização", ": ".join(t for t in (title, message or change) if t))


def _text(exc: Exception) -> str:
    known = isinstance(exc, (UpdateError, app_backup.BackupError, kopia.KopiaError, registry.RegistryError))
    return " ".join(str(exc).split()).rstrip(".") if known else f"erro inesperado ({type(exc).__name__}: {exc})"


def _run(app: str, actor: str, major: bool, accept_data_loss: bool) -> None:
    try:
        record = _prepare(app, actor, major, accept_data_loss)
    except Exception as exc:
        _update(lambda s: s.update(running=None))
        _result(app, "refused", f"{_text(exc)}. O app continua na versão de antes")
        return
    _finish(record)


def _prepare(app: str, actor: str, major: bool, accept_data_loss: bool) -> dict:
    """Tudo até o deploy. Se falhar aqui, o app continua como estava."""
    app_backup.phase("procurando a versão nova")
    check(app)
    saved = _load()["apps"][app]
    pending = _pending(saved, major)
    if not pending:
        problem = next((s["error"] for s in saved["services"] if s["error"]), "")
        raise UpdateError(f"não foi possível procurar a versão nova: {problem}" if problem else "não há versão nova")
    services = {s["service"]: s for s in saved["services"]}
    old = {n: f"{services[n]['image']}:{services[n]['tag']}@{services[n]['digest']}" for n in pending}
    new = {n: _key(services[n], t) for n, t in pending.items()}

    with registry.Registry() as reg:
        for ref in old.values():
            try:
                reg.digest(ref)
            except registry.RegistryError as exc:
                raise UpdateError(f"não haveria como voltar, porque a imagem em uso não está mais no registro ({exc})") from exc

    client = docker.from_env()
    containers = client.api.containers(all=True)
    mine = app_folders.by_app(containers).get(app, [])
    if not any(c["State"] == "running" for c in mine):
        raise UpdateError("o app está parado, e sem ele no ar não dá para saber se a versão nova funciona")
    if app_folders.unsafe_paths(client, app, containers) and not accept_data_loss:
        raise UpdateError("o app grava dados dentro do container, e eles seriam apagados na troca")
    idle = sorted(app_backup.idle_names(app, containers))
    answered = _git.answers(app)

    app_backup.phase("baixando a versão nova")
    _check_space(sum(t.get("size") or 0 for t in pending.values()))
    for ref in new.values():
        _pull(client, ref)

    backup = None
    if app_folders.folders(app, containers):
        made = app_backup.run_backup(app, "antes de atualizar")
        if made["warning"] and not (accept_data_loss and made["warning"].startswith("incompleto")):
            raise UpdateError(made["warning"])
        backup = {k: made[k] for k in ("id", "root", "info")}

    app_backup.phase("trocando a versão")
    record = {
        "app": app, "actor": actor, "commit": "", "deploy": "", "problem": "", "undoing": "", "backup": backup,
        "ids": sorted(c["Id"] for c in mine), "idle": idle, "answered": answered, "refs": sorted(new.values()),
        "change": ", ".join(_change(services[n], t, len(pending) > 1) for n, t in pending.items()),
    }

    def ready(commit: str) -> None:
        record["commit"] = commit
        _update(lambda s: s.update(running=record))

    record["deploy"], record["problem"] = _git.publish(app, old, new, actor, ready)
    _update(lambda s: s.update(running=record))
    return record


def _change(service: dict, target: dict, several: bool) -> str:
    text = f"{service['tag']} para {target['tag']}" if service["tag"] != target["tag"] \
        else f"{target['tag']} mais recente" + (f" ({target['version']})" if target.get("version") else "")
    return f"{service['service']}: {text}" if several else text


def _check_space(download: int) -> None:
    stat = os.statvfs("/")  # No container, "/" fica no disco das imagens do Docker.
    free = stat.f_bavail * stat.f_frsize
    needed = download * 3 + GIB  # A imagem aberta ocupa de duas a três vezes o download.
    if free < needed:
        raise UpdateError(f"sem espaço para a imagem nova: precisa de {needed / GIB:.1f} GB e há {free / GIB:.1f} GB livres".replace(".", ","))


def _pull(client, ref: str) -> None:
    image = image_ref.parse(ref)
    problem = ""
    layers: dict[str, tuple[int, int]] = {}  # Camada: (bytes baixados, tamanho total), só as que informam tamanho.
    shown = None
    try:
        for line in client.api.pull(image["name"], tag=image["digest"], stream=True, decode=True):
            problem = line.get("error") or problem
            detail = line.get("progressDetail") or {}
            if line.get("id") and detail.get("total"):
                layers[line["id"]] = (detail.get("current") or 0, detail["total"])
                done = sum(min(c, t) for c, t in layers.values())
                percent = min(99, int(100 * done / sum(t for _, t in layers.values())))  # 100 só quando o pull acabar.
                if percent != shown:
                    shown = percent
                    app_backup.progress(percent)
    except docker.errors.DockerException as exc:
        problem = str(getattr(exc, "explanation", "") or exc)
    finally:
        app_backup.progress(None)
    if problem:
        raise UpdateError(f"não foi possível baixar {image['name']}:{image['tag']}: {problem[:200]}")


def _changed(app: str, ids: list[str]) -> bool:
    now = app_folders.by_app(docker.from_env().api.containers(all=True)).get(app, [])
    return sorted(c["Id"] for c in now) != ids


def _finish(record: dict) -> None:
    """Espera a versão nova ficar de pé. Se não ficar, desfaz."""
    app = record["app"]
    try:
        problem = record["undoing"] or _problem(record)
        if not problem:
            _update_app(app, failed=[])
            _result(app, "ok", "", record["change"])
        else:
            _undo(record, problem)
    except Exception as exc:
        _result(app, "failed", f"{_text(exc)}. Se o app não estiver bem, restaure o backup marcado como antes de atualizar", record["change"])
    finally:
        _update(lambda s: s.update(running=None))
        try:
            check(app)
        except Exception as exc:
            print(f"[atualização] nova consulta de {app}: {type(exc).__name__}: {exc}", flush=True)


def _problem(record: dict) -> str:
    app = record["app"]
    if record["problem"]:
        return record["problem"]
    app_backup.phase("instalando a versão nova")
    problem = _git.wait(record["deploy"]) if record["deploy"] else ""
    if problem:
        return problem
    app_backup.phase("esperando o app ficar pronto")
    problem = app_backup.wait_up(app, set(record["idle"]), UP_TIMEOUT, STABLE_FOR)
    if problem:
        return problem
    deadline = time.monotonic() + ANSWER_TIMEOUT
    while record["answered"] and not _git.answers(app):
        if time.monotonic() > deadline:
            return "o endereço do app parou de responder"
        time.sleep(3)
    return ""


def _undo(record: dict, problem: str) -> None:
    app = record["app"]
    record["undoing"] = problem
    _update(lambda s: s.update(running=record))
    app_backup.phase("voltando à versão de antes")

    def redeploy() -> str:
        return _git.go_back(app, record["commit"], record["actor"])

    # Se os containers são os mesmos, a versão nova nem chegou a rodar e os dados não mudaram.
    restore = bool(record["backup"]) and _changed(app, record["ids"])
    if restore:
        after = app_backup.put_back(app, record["backup"], redeploy)
    else:
        after = redeploy()
    after = after or app_backup.wait_up(app, set(record["idle"]), UP_TIMEOUT)
    values = {"failed": sorted({*_load()["apps"].get(app, {}).get("failed", []), *record["refs"]})}
    if after:
        _result(app, "failed", f"a versão nova não funcionou ({problem}) e o app também não voltou sozinho: {after}", record["change"], **values)
    else:
        _result(app, "reverted", f"a versão nova não funcionou ({problem}). O app voltou à versão de antes" + (", com os dados do backup" if restore else ""), record["change"], **values)


# ---------- sozinho ----------

def auto_due(saved: dict, slot: float, now: float) -> bool:
    """Atualiza sozinho só o que não foi ignorado, não falhou antes e fica na mesma versão principal."""
    refs = _refs(saved, _pending(saved))
    return bool(saved.get("auto") and refs and not refs & {*saved.get("ignored", []), *saved.get("failed", [])}
                and saved.get("attempted_at", 0) < slot and now - slot < AUTO_WINDOW)


def _tick() -> None:
    now = time.time()
    apps = _git.images()
    settings = app_backup.settings()
    slot = app_backup.last_slot("daily", settings["hour"], settings["timezone"], datetime.now(timezone.utc)).timestamp()
    for app in apps:
        saved = _load()["apps"].get(app, {})
        if now - saved.get("checked_at", 0) > CHECK_EVERY:
            try:
                check(app)
            except (docker.errors.DockerException, LookupError, ValueError) as exc:
                print(f"[atualização] consulta de {app}: {type(exc).__name__}: {exc}", flush=True)
                _update_app(app, checked_at=now)
            time.sleep(1)
            saved = _load()["apps"].get(app, {})
        # Com o backup da agenda na fila, a vez da atualização chega na próxima volta.
        if auto_due(saved, slot, now) and not app_backup.is_busy(app):
            _update_app(app, attempted_at=now)
            app_backup.enqueue(app, "update", lambda app=app: _run(app, "automático", False, False))


def _loop() -> None:
    time.sleep(60)
    while True:
        try:
            _tick()
        except Exception as exc:
            print(f"[atualização] {type(exc).__name__}: {exc}", flush=True)
        time.sleep(300)


def _resume(record: dict) -> None:
    """O painel reiniciou no meio. Se a troca não chegou ao Git, não há o que conferir."""
    images = _git.images().get(record["app"])
    # Sem acesso ao Git agora, não se sabe: confere o app, que é o que importa.
    if images is not None and not set(record["refs"]) & set(images.values()) and not record["undoing"]:
        _update(lambda s: s.update(running=None))
        _result(record["app"], "refused", "o painel reiniciou antes da troca. O app continua na versão de antes")
        return
    _finish(record)


def start(git: Git, log: Callable[[str, str], None]) -> None:
    """Antes de app_backup.start: a operação interrompida precisa ser a primeira da fila."""
    global _git, _log
    _git, _log = git, log
    record = _load()["running"]
    if record:
        app_backup.enqueue(record["app"], "update", lambda: _resume(record))
    threading.Thread(target=_loop, daemon=True, name="app-updates").start()
