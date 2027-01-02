"""Backup e restauração dos dados de cada app, com o Kopia.

Copiar um banco de dados em uso pode gerar um arquivo que não abre. Por isso o app para
durante a cópia. Para a parada ser curta, pastas grandes são copiadas antes com o app no
ar: depois de parar, só o que mudou é lido de novo.

Uma operação por vez. Antes de parar qualquer container, a lista do que parou vai para o
disco: se o painel cair no meio, ele religa os apps e desfaz a restauração ao voltar.
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

import docker

import app_folders
import host_disks
from auth import arquivo_travado
import host_helper
import image_ref
import kopia
from disk_usage import SHARED_ROOTS, SYSTEM_PREFIXES

STATE_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "app-backups.json"
FREQUENCIES = {"off": None, "daily": timedelta(days=1), "weekly": timedelta(days=7)}
GIB = 1024**3
MB = 1024**2
MEDIA_SUBDIR = "midia"  # repositório de mídia fica numa subpasta da pasta de backup
# Abaixo disso a cópia é rápida e uma passada só basta.
WARM_FROM = 200 * MB
STOP_TIMEOUT = 30
UP_TIMEOUT = 180
STABLE_FOR = 10

PROBE = """
for path in /d/*; do
  size=$(timeout "$1" nice -n 19 du -sx --block-size=1 -- "$path" 2>/dev/null | tail -n 1 | cut -f 1)
  echo "$(basename "$path") ${size:--} $(stat -f -c '%a %S' "$path")"
done
"""


class BackupError(RuntimeError):
    pass


# ---------- estado ----------

_state_lock = threading.RLock()


def _load() -> dict:
    try:
        state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        state = {}
    state.setdefault("settings", {})
    for key, value in {"hour": 3, "timezone": "America/Sao_Paulo", "location": kopia.DEFAULT_LOCATION, "mirror": "", "password": ""}.items():
        state["settings"].setdefault(key, value)
    state.setdefault("apps", {})
    state.setdefault("journal", None)
    return state


def _save(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    # Guarda a chave do repositório: só o painel lê.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False, indent=2)
        fh.flush()
        os.fsync(fh.fileno())
    tmp.replace(STATE_FILE)


def _update(change: Callable[[dict], None]) -> dict:
    # A trava de arquivo vale entre processos: o Rust grava o mesmo arquivo com a mesma trava.
    with _state_lock, arquivo_travado(STATE_FILE):
        state = _load()
        change(state)
        _save(state)
        return state


def _update_app(app: str, **values) -> None:
    _update(lambda s: s["apps"].setdefault(app, {}).update(values))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- repositório ----------

def _repository(state: dict) -> kopia.Repository:
    s = state["settings"]
    if not s["password"]:
        raise BackupError("Nenhum backup foi feito ainda.")
    return kopia.Repository(s["location"], s["password"])


def _ensure_repository() -> kopia.Repository:
    """Repositório pronto para gravar. Na primeira vez, cria com uma chave nova."""
    state = _load()
    if state["settings"]["password"]:
        repo = _repository(state)
        repo.connect()
        return repo
    location, password = state["settings"]["location"], secrets.token_urlsafe(32)
    _make_location(location)
    # A chave é gravada antes: um repositório criado sem ela salva não abriria nunca mais.
    _update(lambda s: s["settings"].update(password=password))
    repo = kopia.Repository(location, password)
    try:
        repo.create()
    except kopia.KopiaError as exc:
        _update(lambda s: s["settings"].update(password=""))
        if "found existing data" in str(exc):
            raise BackupError(f"Já existem backups em {location}. Informe a chave de recuperação deles em Configurações, Backup.") from exc
        raise
    return repo


def _make_location(location: str) -> None:
    """A pasta padrão pode não existir ainda. Uma escolhida pela pessoa precisa existir: pode ser um disco desmontado."""
    if location == kopia.DEFAULT_LOCATION:
        host_helper.run(["true"], volumes={location: {"bind": "/d", "mode": "rw"}})


def connect_existing(password: str) -> None:
    """Abre um repositório que já está no destino, por exemplo depois de reinstalar o servidor."""
    if status()["job"]:
        raise BackupError("Há um backup em andamento. Espere terminar.")
    kopia.Repository(_load()["settings"]["location"], password).connect()
    _update(lambda s: s["settings"].update(password=password))


def settings() -> dict:
    return _load()["settings"]


def recovery_key() -> str:
    return _load()["settings"]["password"]


def update_settings(hour: int, zone: str, location: str, mirror: str = "") -> None:
    location = "/" + location.strip().strip("/")
    mirror = "/" + mirror.strip().strip("/") if mirror.strip().strip("/") else ""
    if not 0 <= hour <= 23:
        raise ValueError("Horário inválido.")
    try:
        ZoneInfo(zone)
    except Exception as exc:
        raise ValueError("Fuso horário inválido.") from exc
    current = _load()["settings"]
    if mirror:
        _check_mirror(mirror, location)
    if mirror != current["mirror"] and mirror:
        _check_folder(mirror)
    if location != current["location"]:
        if ".." in location.split("/") or location in SHARED_ROOTS or f"{location}/".startswith(SYSTEM_PREFIXES):
            raise ValueError("Escolha uma pasta só para os backups, como /mnt/backup/verticelab.")
        if app_folders._inside(location, "/srv/stacks") or app_folders._inside(location, "/var/lib/docker"):
            raise ValueError("Essa pasta guarda os dados dos apps. Escolha outra para os backups.")
        if status()["job"]:
            raise BackupError("Há um backup em andamento. Espere terminar.")
        _check_folder(location)
        # Outro destino é outro repositório. O anterior fica no disco, com a mesma chave de antes.
        password = current["password"]
        new = kopia.Repository(location, password) if password else None
        if new:
            try:
                new.connect()
            except kopia.KopiaError:
                try:
                    new.create()
                except kopia.KopiaError as exc:
                    raise BackupError(f"Não foi possível usar {location}: {exc}.") from exc
    _update(lambda s: s["settings"].update(hour=hour, timezone=zone, location=location, mirror=mirror))


def _check_mirror(mirror: str, location: str) -> None:
    """Destino externo: outra pasta, fora da principal e fora das pastas dos apps."""
    if ".." in mirror.split("/") or mirror in SHARED_ROOTS or f"{mirror}/".startswith(SYSTEM_PREFIXES):
        raise ValueError("Escolha uma pasta só para a cópia externa, como /mnt/usb/verticelab.")
    if app_folders._inside(mirror, "/srv/stacks") or app_folders._inside(mirror, "/var/lib/docker"):
        raise ValueError("Essa pasta guarda os dados dos apps. Escolha outra para a cópia externa.")
    if app_folders._inside(mirror, location) or app_folders._inside(location, mirror):
        raise ValueError("A cópia externa precisa estar em outra pasta, fora da pasta principal de backup.")


def media_location(location: str, app: str) -> str:
    """Pasta do repositório de mídia de um app, dentro da pasta de backup. Um repositório por app: assim a cópia
    externa pode levar só os apps escolhidos e cada um tem retenção e conferência próprias."""
    return f"{location}/{MEDIA_SUBDIR}/{app}"


def _media_password(state: dict, app: str) -> str:
    return ((state.get("media") or {}).get(app) or {}).get("password", "")


def _media_apps(state: dict) -> list[tuple[str, str]]:
    """Apps com repositório de mídia criado, e a pasta de cada um. Vazio quando não há mídia (caminho de hoje)."""
    location = state["settings"]["location"]
    return [(app, media_location(location, app)) for app in sorted(state.get("media") or {}) if _media_password(state, app)]


def _levar_externo(state: dict, app: str) -> bool:
    """Se a mídia do app vai ao destino externo. Padrão: vai. Quem decide é a pessoa, na tela de backup do app."""
    return bool(((state.get("apps") or {}).get(app) or {}).get("externo", True))


def _media_to_mirror(state: dict) -> list[tuple[str, str]]:
    """Mídia que entra na cópia externa: só os apps marcados para levar."""
    return [(app, path) for app, path in _media_apps(state) if _levar_externo(state, app)]


def mirror_space(target: str, location: str, media: list[str] | tuple = ()) -> tuple[int, int]:
    """Bytes livres no destino externo e bytes que os repositórios ocupam hoje (principal e, se houver, de mídia).
    Confere antes da cópia, para avisar com clareza em vez de falhar no meio do envio."""
    script = (
        "import os, shutil\n"
        "free = shutil.disk_usage('/mirror').free\n"
        "roots = ['/repo'] + sorted('/' + r for r in os.listdir('/') if r.startswith('midia'))\n"
        "used = sum(os.path.getsize(os.path.join(d, f)) for r in roots for d, _, fs in os.walk(r) for f in fs)\n"
        "print(free, used)\n"
    )
    mounts = [kopia.bind(target, "/mirror"), kopia.bind(f"{location}/{kopia.REPO_SUBDIR}", "/repo")]
    for i, path in enumerate(media):
        mounts.append(kopia.bind(f"{path}/{kopia.REPO_SUBDIR}", f"/midia{i}"))
    result = host_helper.run(
        ["python3", "-c", script],
        mounts=mounts,
        timeout=kopia.LONG,
    )
    free, used = (int(v) for v in result.stdout.split()[:2])
    return free, used


def mirror_preview() -> dict:
    """Tamanho de cada app no último backup bom e o espaço do destino externo, para decidir antes do envio.
    Sem destino, só mostra os tamanhos. Se o destino não puder ser medido, devolve o motivo."""
    state = _load()
    target = state["settings"]["mirror"]
    apps = sorted(
        ({"app": app, "size": (data.get("last_ok") or {}).get("size", 0)} for app, data in state["apps"].items()),
        key=lambda item: -item["size"],
    )
    preview = {"target": target, "apps": apps, "total": sum(a["size"] for a in apps), "free": None, "error": ""}
    if not target:
        return preview
    try:
        preview["free"], preview["used"] = mirror_space(target, state["settings"]["location"], [p for _, p in _media_to_mirror(state)])
    except (docker.errors.DockerException, ValueError, OSError) as exc:
        preview["error"] = f"não deu para medir o destino: {exc}"
    return preview


def _mirror() -> str:
    """Copia os repositórios para o destino externo, se houver um. Devolve um aviso, ou vazio: o backup já está salvo.
    Cada repositório de mídia é copiado à parte: uma falha aponta o app, e os outros seguem."""
    state = _load()
    target = state["settings"]["mirror"]
    if not target:
        return ""
    media = _media_to_mirror(state)
    try:
        free, used = mirror_space(target, state["settings"]["location"], [path for _, path in media])
        if used > free:
            text = (f"o backup está salvo, mas a cópia externa em {target} não foi feita: o repositório precisa de "
                    f"{used / GIB:.1f} GB e há {free / GIB:.1f} GB livres no destino")
            _log("backup", text)
            return text
    except (docker.errors.DockerException, ValueError, OSError):
        # Não deu para medir (por exemplo, a pasta sumiu): a própria cópia dirá o motivo.
        pass
    try:
        _repository(state).sync_to(target)
    except (BackupError, kopia.KopiaError) as exc:
        _log("backup", f"cópia externa em {target} falhou: {exc}")
        return f"o backup está salvo, mas a cópia externa em {target} falhou: {exc}"
    failed = []
    for app, path in media:
        try:
            kopia.Repository(path, _media_password(state, app)).sync_to(f"{target}/{MEDIA_SUBDIR}/{app}")
            _update_app(app, midia_externo_em=_now())
        except (BackupError, kopia.KopiaError) as exc:
            failed.append(f"{app} ({exc})")
    if failed:
        text = f"o backup está salvo, mas a mídia não foi copiada para o externo de: {'; '.join(failed)}"
        _log("backup", text)
        return text
    return ""


def _check_folder(location: str) -> None:
    try:
        result = host_helper.run(["test", "-d", "/d"], mounts=[kopia.bind(location, "/d")])
    except docker.errors.DockerException as exc:
        raise ValueError(f"A pasta {location} não existe no servidor.") from exc
    if result.code != 0:
        raise ValueError(f"{location} não é uma pasta.")


def _disks_of(path: str, depth: int = 0) -> set[str]:
    """Discos físicos onde o caminho pode estar. Uma união mergerfs espalha os arquivos pelos discos dela:
    conta todos (é conservador: avisa se qualquer um for o mesmo disco do backup)."""
    owner = max((v for v in host_disks.install_volumes() if app_folders._inside(path, v["mount"]) or v["mount"] == "/"),
                key=lambda v: len(v["mount"]), default=None)
    if owner is None:
        return set()
    if owner["fs"] == "mergerfs" and depth < 4:
        return set().union(*(_disks_of(branch, depth + 1) for branch in owner["source"].split(":")))
    return set(owner["disks"])


# ---------- pastas de cada app ----------

def _containers() -> list[dict]:
    return docker.from_env().api.containers(all=True)


def _chosen(app: str, containers: list[dict], state: dict) -> list[dict]:
    """Pastas do app, com o que entra no backup. Pasta usada por outros apps só entra se a pessoa marcar."""
    location = state["settings"]["location"]
    choices = state["apps"].get(app, {}).get("folders", {})
    found = app_folders.folders(app, containers)
    for f in found:
        # A pasta dos próprios backups cresceria a cada cópia.
        f["blocked"] = app_folders._overlap(f["path"], location) or app_folders._overlap(f["path"], kopia.CONFIG_DIR)
        f["included"] = not f["blocked"] and choices.get(f["path"], not f["shared_with"])
    return found


def _probe(folders: list[dict], seconds: int) -> dict[str, dict]:
    """Tamanho de cada pasta e espaço livre no disco dela. Tamanho None se não deu tempo de somar."""
    if not folders:
        return {}
    result = host_helper.run(
        ["sh", "-c", PROBE, "probe", str(seconds)],
        timeout=seconds * len(folders) + 60,
        cap_add=("DAC_READ_SEARCH",),
        mounts=[kopia.folder_mount(f, f"/d/{f['key']}", True) for f in folders],
    )
    if result.code != 0:
        raise BackupError(f"Não foi possível ler as pastas do app: {result.stderr.strip()[-200:]}")
    found = {}
    for line in result.stdout.splitlines():
        key, size, blocks, block_size = line.split()
        found[key] = {"size": int(size) if size.isdigit() else None, "free": int(blocks) * int(block_size)}
    return found


def resolve(name: str, containers: list[dict] | None = None) -> str:
    """App a que o nome se refere: projeto do Compose ou container. Levanta LookupError se não existir."""
    apps = app_folders.by_app(containers if containers is not None else _containers())
    if name in apps:
        return name
    for app, members in apps.items():
        if any(f"/{name}" in c["Names"] for c in members):
            return app
    raise LookupError(f"{name} não tem containers neste servidor.")


def detail(name: str) -> dict:
    """Pastas, avisos e backups de um app."""
    containers = _containers()
    app = resolve(name, containers)
    state = _load()
    folders = _chosen(app, containers, state)
    saved: list[dict] = []
    error = ""
    if state["settings"]["password"]:
        try:
            saved = _visible(_repository(state).snapshots(app))
        except (kopia.KopiaError, ValueError) as exc:
            error = f"Não foi possível ler os backups: {exc}."
    location = state["settings"]["location"]
    disks = _disks_of(location)
    return {
        "app": app,
        "folders": folders,
        "unsafe": app_folders.unsafe_paths(docker.from_env(), app, containers),
        "pauses": sorted({app_folders.app_of(c) for c in app_folders.to_pause(app, [f["path"] for f in folders if f["included"]], containers)}),
        "snapshots": saved,
        "error": error,
        "location": location,
        "version": _version(app),
        "images": running_images(app, containers),
        "pinned": app_folders.pinned(app, containers),
        "restored": state["apps"].get(app, {}).get("restored"),
        "media": {
            "keys": (state["apps"].get(app, {}) or {}).get("media") or [],
            "externo": _levar_externo(state, app),
            "externo_em": (state["apps"].get(app, {}) or {}).get("midia_externo_em", ""),
        },
        "same_disk": bool(disks) and any(disks & _disks_of(f["path"]) for f in folders if f["included"]),
        **_app_view(app, state),
    }


def sizes(name: str) -> dict:
    containers = _containers()
    app = resolve(name, containers)
    return {"sizes": {key: v["size"] for key, v in _probe(app_folders.folders(app, containers), 60).items()}}


def _visible(snapshots: list[dict]) -> list[dict]:
    return [s for s in snapshots if s["tags"].get("etapa") != "previa"]


def _app_view(app: str, state: dict) -> dict:
    saved = state["apps"].get(app, {})
    return {"frequency": saved.get("frequency", "off"), "last": saved.get("last"), "last_ok": saved.get("last_ok")}


def summary(app: str) -> dict:
    """Situação do backup sem consultar o Docker nem o Kopia, para a tela do app."""
    try:
        return _app_view(app, _load())
    except (OSError, ValueError):
        return {"frequency": "off", "last": None, "last_ok": None}


def overview() -> dict:
    state = _load()
    apps = sorted(app_folders.by_app(_containers()))
    settings = {k: v for k, v in state["settings"].items() if k != "password"}
    return {
        "settings": {**settings, "ready": bool(state["settings"]["password"])},
        "apps": [{"app": app, **_app_view(app, state)} for app in apps],
        **status(),
    }


def update_app(name: str, frequency: str | None, folders: dict[str, bool] | None,
               media: dict[str, bool] | None = None, externo: bool | None = None) -> None:
    containers = _containers()
    app = resolve(name, containers)
    values: dict = {}
    if frequency is not None:
        values.update(_schedule_values(frequency))
    if folders is not None:
        known = {f["path"] for f in _chosen(app, containers, _load()) if not f["blocked"]}
        if set(folders) - known:
            raise ValueError("Pasta desconhecida ou que não pode entrar no backup.")
        values["folders"] = folders
    if media is not None:
        # Mídia: a pasta tem de entrar no backup, e ao menos uma pasta comum fica no principal.
        chosen = [f for f in _chosen(app, containers, _load()) if not f["blocked"] and f["included"]]
        by_path = {f["path"]: f for f in chosen}
        if set(media) - set(by_path):
            raise ValueError("A mídia só pode ser uma pasta que entra no backup.")
        marked = [by_path[p]["key"] for p, on in media.items() if on and p in by_path]
        if chosen and len(marked) >= len(chosen):
            raise ValueError("Mantenha ao menos uma pasta comum no backup principal.")
        values["media"] = marked
    if externo is not None:
        values["externo"] = bool(externo)
    _update_app(app, **values)


def schedule_all(frequency: str) -> int:
    values = _schedule_values(frequency)
    apps = list(app_folders.by_app(_containers()))

    def change(state: dict) -> None:
        for app in apps:
            state["apps"].setdefault(app, {}).update(values)

    _update(change)
    return len(apps)


def _schedule_values(frequency: str) -> dict:
    if frequency not in FREQUENCIES:
        raise ValueError("Frequência inválida: use off, daily ou weekly.")
    # O primeiro sai no próximo horário, não no instante em que a pessoa liga a agenda.
    return {"frequency": frequency, "attempted_at": time.time()}


# ---------- fila ----------

_queue: deque[dict] = deque()
_wake = threading.Condition()
_job: dict | None = None
_log: Callable[[str, str], None] = lambda action, text: None
_deploying: Callable[[str], bool] = lambda app: False


def status() -> dict:
    with _wake:
        job = dict(_job, run=None) if _job else None
        queue = [j["app"] for j in _queue]
        if not _job and not _queue:
            state = _load()
            job = state.get("job")
            queue = [j["app"] for j in state.get("queue", [])] if state.get("queue") else []
        return {"job": job, "queue": queue}


def _publica_job() -> None:
    """Grava no arquivo de estado o que roda agora e a fila, no mesmo formato de status(). Some quando termina.

    Processos separados não veem a memória um do outro: por isso vai no arquivo, com escrita atômica. O Rust
    lê daqui o que pausa e responde status() igual ao Python.
    """
    with _wake:
        dados = None if _job is None else {k: (list(v) if k == "pauses" else v) for k, v in _job.items() if k != "run"}
        fila = [{"app": j["app"], "kind": j["kind"], "since": j["since"]} for j in _queue]
    try:
        _update(lambda s: s.update(job=dados, queue=fila))
    except OSError as exc:
        print(f"[backup] não gravou o andamento: {exc}", flush=True)


def _limpa_job_interrompido() -> None:
    """Um painel que reiniciou não tem operação rodando: o que ficou no arquivo foi interrompido.
    A fila gravada passa a ser a da memória (pode já ter a atualização retomada na subida)."""
    _publica_job()


def is_busy(app: str) -> bool:
    """Há operação em andamento ou na fila que para ou altera este app."""
    with _wake:
        return any(app == j["app"] or app in j.get("pauses", []) for j in [*([_job] if _job else []), *_queue])


def enqueue(app: str, kind: str, run: Callable[[], None]) -> None:
    with _wake:
        if any(j["app"] == app for j in [*([_job] if _job else []), *_queue]):
            raise BackupError(f"Já há uma operação de backup em andamento ou na fila para {app}.")
        _queue.append({"app": app, "kind": kind, "phase": "na fila", "run": run, "since": time.time()})
        _wake.notify()
    _publica_job()


def phase(text: str) -> None:
    with _wake:
        if not _job:
            return
        antes = _job.get("phase")
        _job["phase"] = text
        _job["percent"] = None  # Cada etapa começa sem porcentagem até informar uma.
        mudou = _job["phase"] != antes
    if mudou:
        _publica_job()


def progress(percent: int | None) -> None:
    """Porcentagem da etapa atual, de 0 a 100. None quando a etapa não informa."""
    with _wake:
        if not _job:
            return
        antes = _job.get("percent")
        _job["percent"] = None if percent is None else max(0, min(100, int(percent)))
        mudou = _job["percent"] != antes
    if mudou:
        _publica_job()


def _worker() -> None:
    global _job
    while True:
        with _wake:
            while not _queue:
                _wake.wait()
            _job = _queue.popleft()
            job = _job
        _publica_job()
        try:
            recover()  # Só há o que recuperar se a operação anterior não conseguiu se desfazer.
            job["run"]()
        except Exception as exc:
            # Quem roda já registrou o motivo. Aqui só se garante que a fila continua.
            print(f"[backup] {job['kind']} de {job['app']}: {type(exc).__name__}: {exc}", flush=True)
        finally:
            with _wake:
                _job = None
            _publica_job()


# ---------- parar e religar ----------

def _stop(app: str, paths: list[str], containers: list[dict]) -> list[str]:
    """Para o que grava nas pastas e devolve os ids, na ordem de religar."""
    order = app_folders.to_pause(app, paths, containers)
    ids = [c["Id"] for c in order]
    with _wake:
        if _job:
            _job["pauses"] = sorted({app_folders.app_of(c) for c in order})
    _publica_job()
    _update(lambda s: s.update(journal={"app": app, "stopped": ids, "undo": None}))
    client = docker.from_env(timeout=STOP_TIMEOUT * 3)
    for container_id in reversed(ids):
        container = client.containers.get(container_id)
        limit = container.attrs["Config"].get("StopTimeout") or 0
        container.stop(timeout=max(limit, STOP_TIMEOUT))
        container.reload()
        if container.status in ("running", "restarting"):
            raise BackupError(f"o container {container.name} não parou")
    return ids


def _resume() -> list[str]:
    """Religa o que a operação parou. Com uma restauração pela metade, o app continua parado."""
    journal = _load()["journal"]
    if not journal or journal.get("undo"):
        return []
    return _start(journal["stopped"])


def _start(ids: list[str]) -> list[str]:
    """Religa os containers. Devolve o que não subiu."""
    problems = []
    client = docker.from_env(timeout=120)
    for container_id in ids:
        try:
            client.containers.get(container_id).start()
        except docker.errors.NotFound:
            continue  # Recriado por um deploy: o novo já está no ar.
        except docker.errors.DockerException as exc:
            problems.append(str(exc)[:200])
    if not problems:
        _update(lambda s: s.update(journal=None))
    return problems


STATUS_TEXT = {
    "restarting": "fecha logo depois de abrir", "exited": "parou", "dead": "parou com falha", "created": "não iniciou",
    "starting": "não terminou de iniciar", "unhealthy": "está no ar, mas acusa falha",
}


def idle_names(app: str, containers: list[dict]) -> set[str]:
    """Containers do app que já estavam parados: não se espera que voltem."""
    return {c["Names"][0].lstrip("/") for c in app_folders.by_app(containers).get(app, []) if c.get("State") != "running"}


def wait_up(app: str, idle: set[str], seconds: float = UP_TIMEOUT, stable: float = STABLE_FOR) -> str:
    """Espera os containers do app ficarem de pé e estáveis. Devolve o problema, ou vazio."""
    client = docker.from_env()
    deadline = time.monotonic() + seconds
    good_since, seen = None, None
    problem = "nenhum container"
    while time.monotonic() < deadline:
        problem, snapshot = "", []
        for c in app_folders.by_app(client.api.containers(all=True)).get(app, []):
            try:
                info = client.api.inspect_container(c["Id"])
            except docker.errors.NotFound:
                problem = "containers sendo recriados"
                break
            st = info["State"]
            name = info["Name"].lstrip("/")
            if name in idle and st["Status"] != "running":
                continue
            snapshot.append((info["Id"], info["RestartCount"], st["StartedAt"]))
            policy = (info["HostConfig"].get("RestartPolicy") or {}).get("Name")
            if st["Status"] == "exited" and st["ExitCode"] == 0 and policy in ("", "no", "on-failure", None):
                continue  # Tarefa de preparação, que roda e termina.
            health = (st.get("Health") or {}).get("Status")
            if st["Status"] != "running" or health in ("starting", "unhealthy"):
                now = health if st["Status"] == "running" else st["Status"]
                problem = f"{name} {STATUS_TEXT.get(now, f'está {now}')}"
        if not snapshot and not problem:
            problem = "nenhum container"
        if problem or snapshot != seen:
            good_since, seen = None, snapshot
        if not problem:
            good_since = good_since or time.monotonic()
            if time.monotonic() - good_since >= stable:
                return ""
        time.sleep(2)
    return problem or "o container reinicia sem parar"


# ---------- backup ----------

# Versão do compose e imagens no momento do backup. O main liga à leitura do Git.
_version: Callable[[str], str] = lambda app: ""


def running_images(app: str, containers: list[dict]) -> dict[str, str]:
    """Imagem exata de cada serviço. Com o digest, dá para voltar a ela mesmo que a tag, como latest, já aponte para outra."""
    client = docker.from_env()
    found = {}
    for c in app_folders.by_app(containers).get(app, []):
        attrs = client.api.inspect_container(c["Id"])
        ref = attrs["Config"]["Image"]
        try:
            known = client.api.inspect_image(attrs["Image"]).get("RepoDigests") or []
        except docker.errors.ImageNotFound:
            known = []
        digests = {d.partition("@")[2] for d in known if image_ref.same_image(d, ref)}
        image = image_ref.parse(ref)
        if not digests and attrs.get("ImageManifestDescriptor"):
            # Docker com containerd: a imagem perde o nome quando a tag passa para outra, mas o id é o digest.
            digests = {attrs["Image"]}
        digest = image["digest"] if image["digest"] in digests or not digests else sorted(digests)[0]
        found[app_folders.service_of(c)] = f"{image['name']}:{image['tag']}@{digest}" if digest else ref
    return found


def _describe(app: str, folders: list[dict], containers: list[dict]) -> str:
    keep = ("key", "kind", "source", "path", "uses")
    return json.dumps({
        "folders": [{k: f[k] for k in keep} for f in folders],
        "version": _version(app),
        "images": running_images(app, containers),
    }, ensure_ascii=False)


def _check_space(repo: kopia.Repository, app: str, total: int | None, saved: list[dict]) -> None:
    if total is None:
        raise BackupError("não deu tempo de somar o tamanho das pastas, então não dá para saber se o backup cabe")
    free = repo.available()
    known = max((s["size"] for s in saved), default=0)
    # O que já está guardado não ocupa de novo. A folga cobre o que mudou e não deixa o disco cheio.
    needed = max(total - known, 0) + max(total // 10, GIB // 2)
    if needed > free:
        raise BackupError(f"sem espaço no destino: precisa de {needed / GIB:.1f} GB e há {free / GIB:.1f} GB livres")


def _copy(repo: kopia.Repository, app: str, folders: list[dict], containers: list[dict], reason: str,
          extra_tags: dict[str, str] | None = None) -> dict:
    """Snapshot das pastas, com o app já parado. extra_tags liga a cópia de mídia ao backup principal."""
    made = repo.snapshot(app, folders, {"motivo": reason, **(extra_tags or {})}, _describe(app, folders, containers))
    repo.verify(made["id"], 0)
    return made


def run_backup(app: str, reason: str) -> dict:
    """Faz o backup e registra o resultado. Levanta BackupError quando não houve backup."""
    started = time.time()
    _update_app(app, attempted_at=started)
    try:
        made, warning = _backup(app, reason)
        # Depois que o app voltou: a cópia externa lê o repositório, não o app.
        mirror_warning = _mirror()
        warning = "; ".join(w for w in (warning, mirror_warning) if w)
    except Exception as exc:
        text = str(exc) if isinstance(exc, (BackupError, kopia.KopiaError)) else f"erro inesperado ({type(exc).__name__}: {exc})"
        _update_app(app, last={"state": "failed", "at": _now(), "message": text})
        _log("backup", f"backup de {app} falhou: {text}")
        raise BackupError(text) from exc
    result = {"state": "warning" if warning else "ok", "at": _now(), "message": warning, "size": made["size"], "id": made["id"]}
    # Com aviso, a cópia das pastas também foi feita e conferida: ela existe e pode ser restaurada.
    _update_app(app, last=result, last_ok=result)
    _log("backup", f"backup de {app} concluído" + (f", com aviso: {warning}" if warning else ""))
    return {**made, "warning": warning}


def _backup(app: str, reason: str) -> tuple[dict, str]:
    if _deploying(app):
        raise BackupError("há um deploy em andamento neste app")
    phase("conferindo as pastas")
    client = docker.from_env()
    containers = _containers()
    if app not in app_folders.by_app(containers):
        raise BackupError("o app não tem containers")
    state = _load()
    folders = [f for f in _chosen(app, containers, state) if f["included"]]
    unsafe = app_folders.unsafe_paths(client, app, containers)
    if not folders:
        if unsafe:
            raise BackupError("o app grava dentro do container, fora de uma pasta do servidor. Não há o que copiar, e os dados somem quando ele é recriado")
        raise BackupError("nenhuma pasta escolhida para copiar")
    all_folders = folders
    folders, media_folders = split_media(app, folders, state)
    repo = _ensure_repository()
    saved = repo.snapshots(app)
    probe = _probe(folders, 1800)
    values = [probe.get(f["key"], {}).get("size") for f in folders]
    total = None if None in values else sum(values)
    _check_space(repo, app, total, saved)

    early = None
    if total >= WARM_FROM:
        phase("copiando com o app no ar")
        try:
            early = repo.snapshot(app, folders, {"etapa": "previa"}, "")
        except kopia.KopiaError as exc:
            if "sem espaço" in str(exc):
                raise
            # Arquivos que mudam durante a leitura dão erro aqui. A cópia que vale é a próxima.
    phase("copiando com o app parado")
    try:
        ids = _stop(app, [f["path"] for f in all_folders], containers)
        made = _copy(repo, app, folders, containers, reason)
        media_warning = _copy_media(app, media_folders, containers, reason, made["id"])
    finally:
        problems = _resume()
    for old in [early, *(s for s in saved if s["tags"].get("etapa") == "previa")]:
        if old:
            repo.delete(old["id"])
    if problems:
        return made, "; ".join(w for w in (f"a cópia foi feita, mas o app não voltou: {problems[0]}", media_warning) if w)
    if ids:
        phase("esperando o app voltar")
        problem = wait_up(app, idle_names(app, containers))
        if problem:
            return made, "; ".join(w for w in (f"a cópia foi feita, mas o app não voltou ao normal: {problem}", media_warning) if w)
    if unsafe:
        names = ", ".join(unsafe[0]["files"][:2])
        return made, "; ".join(w for w in (f"incompleto: o app também grava dentro do container ({names}), e isso não é copiado", media_warning) if w)
    return made, media_warning


def split_media(app: str, folders: list[dict], state: dict) -> tuple[list[dict], list[dict]]:
    """Separa as pastas marcadas como mídia do app. Sem marcação (o padrão), tudo fica no repositório principal."""
    marked = set(((state.get("apps") or {}).get(app) or {}).get("media") or [])
    if not marked:
        return folders, []
    main = [f for f in folders if f["key"] not in marked]
    if not main:
        raise BackupError("todas as pastas escolhidas são de mídia: mantenha também uma pasta comum")
    return main, [f for f in folders if f["key"] in marked]


def _ensure_media_repository(app: str) -> kopia.Repository:
    """Repositório de mídia do app, numa subpasta da pasta de backup. Na primeira vez, cria com chave nova."""
    state = _load()
    location = media_location(state["settings"]["location"], app)
    password = _media_password(state, app)
    if password:
        repo = kopia.Repository(location, password)
        repo.connect()
        return repo
    password = secrets.token_urlsafe(32)
    # Garante a pasta antes do Kopia, que não cria a pasta de destino sozinho.
    host_helper.run(["mkdir", "-p", f"/d/{MEDIA_SUBDIR}/{app}"], volumes={state["settings"]["location"]: {"bind": "/d", "mode": "rw"}})
    _update(lambda s: s.setdefault("media", {}).setdefault(app, {}).update(password=password))
    repo = kopia.Repository(location, password)
    try:
        repo.create()
    except kopia.KopiaError:
        _update(lambda s: s.setdefault("media", {}).setdefault(app, {}).update(password=""))
        raise
    return repo


def _copy_media(app: str, folders: list[dict], containers: list[dict], reason: str, principal: str = "") -> str:
    """Copia as pastas de mídia para o repositório próprio. Devolve um aviso, ou vazio.
    Sem pastas de mídia, não faz nada: é o caminho de hoje."""
    if not folders:
        return ""
    try:
        _copy(_ensure_media_repository(app), app, folders, containers, reason, {"principal": principal} if principal else None)
    except (kopia.KopiaError, BackupError) as exc:
        _log("backup", f"cópia da mídia de {app} falhou: {exc}")
        return f"a mídia de {app} não foi copiada: {exc}"
    return ""


def request_backup(name: str) -> str:
    app = resolve(name)
    enqueue(app, "backup", lambda: run_backup(app, "manual"))
    return app


# ---------- restauração ----------

def request_restore(name: str, snapshot_id: str, after: Callable[[dict], str] | None = None) -> str:
    """Pede a restauração. after roda com os dados prontos, antes de o app subir, e devolve um aviso ou vazio."""
    app = resolve(name)
    chosen = next((s for s in _visible(_repository(_load()).snapshots(app)) if s["id"] == snapshot_id), None)
    if chosen is None:
        raise LookupError("Esse backup não existe mais.")
    enqueue(app, "restore", lambda: run_restore(app, chosen, after))
    return app


def run_restore(app: str, chosen: dict, after: Callable[[dict], str] | None = None) -> None:
    # Fica no disco até o fim: é por aqui que recover sabe que o painel caiu no meio.
    _update_app(app, restoring={"from": chosen["at"], "done": False})
    try:
        warning = _restore(app, chosen, after)
    except Exception as exc:
        text = str(exc) if isinstance(exc, (BackupError, kopia.KopiaError)) else f"erro inesperado ({type(exc).__name__}: {exc})"
        _finish_restore(app, "failed", text, chosen["at"])
        _log("backup", f"restauração de {app} falhou: {text}")
        raise BackupError(text) from exc
    _finish_restore(app, "warning" if warning else "ok", warning, chosen["at"])
    _log("backup", f"dados de {app} restaurados do backup de {chosen['at'][:16]}" + (f", com aviso: {warning}" if warning else ""))


def _finish_restore(app: str, state: str, message: str, source: str | None) -> None:
    _update_app(app, restored={"state": state, "at": _now(), "message": message, "from": source}, restoring=None)


def _media_copy_of(state: dict, app: str, chosen: dict) -> dict | None:
    """Cópia de mídia do app que foi feita junto com este backup principal. None se não houve mídia nele."""
    if not _media_password(state, app):
        return None
    repo = kopia.Repository(media_location(state["settings"]["location"], app), _media_password(state, app))
    repo.connect()
    return next((s for s in repo.snapshots(app) if s["tags"].get("principal") == chosen["id"]), None)


def _restore(app: str, chosen: dict, after: Callable[[dict], str] | None) -> str:
    if _deploying(app):
        raise BackupError("há um deploy em andamento neste app")
    containers = _containers()
    state = _load()
    folders = [f for f in _chosen(app, containers, state) if not f["blocked"]]
    folders, media_now = split_media(app, folders, state)
    pairs, missing = app_folders.match(chosen["info"].get("folders") or [], folders)
    if missing or not pairs:
        lost = ", ".join(sorted({u["dest"] for f in missing for u in f["uses"]})) or "nenhuma pasta"
        raise BackupError(f"o app não usa mais as pastas deste backup ({lost}). Nada foi alterado")
    repo = _repository(state)
    repo.connect()
    targets = [t for _, t in pairs]

    # A mídia: se a cópia tem a sua, volta junto. Se não tem, a mídia atual do servidor não é tocada.
    media_copy = _media_copy_of(state, app, chosen) if media_now else None
    media_pairs: list[tuple[dict, dict]] = []
    media_repo = None
    if media_copy:
        media_repo = kopia.Repository(media_location(state["settings"]["location"], app), _media_password(state, app))
        media_repo.connect()
        media_pairs, media_missing = app_folders.match(media_copy["info"].get("folders") or [], media_now)
        if media_missing or not media_pairs:
            raise BackupError("o app não usa mais as pastas de mídia deste backup. Nada foi alterado")

    # Tudo que pode dar errado sem tocar nos dados vem antes de parar o app.
    phase("conferindo o backup inteiro")
    repo.verify(chosen["id"], 100)
    probe = _probe(targets, 1800)
    current = [v["size"] for v in probe.values()]
    now_size = None if None in current else sum(current)
    _check_space(repo, app, now_size, repo.snapshots(app))
    if chosen["size"] - now_size > min(v["free"] for v in probe.values()):
        raise BackupError("os dados do backup não cabem no disco do app. Nada foi alterado")
    media_targets = [t for _, t in media_pairs]
    if media_repo is not None:
        media_repo.verify(media_copy["id"], 100)
        media_probe = _probe(media_targets, 1800)
        media_sizes = [v["size"] for v in media_probe.values()]
        media_now_size = None if None in media_sizes else sum(media_sizes)
        if media_now_size is None or media_now_size > media_repo.available():
            raise BackupError(
                "a cópia de segurança da mídia não cabe no destino: "
                f"precisa de {(media_now_size or 0) / GIB:.1f} GB e há {media_repo.available() / GIB:.1f} GB livres. Nada foi alterado"
            )

    try:
        phase("guardando o estado atual")
        ids = _stop(app, [t["path"] for t in targets + media_targets], containers)
        safety = _copy(repo, app, targets, containers, "antes de restaurar")
        undo = {"root": safety["root"], "folders": [{k: t[k] for k in ("key", "kind", "source")} for t in targets]}
        if media_repo is not None:
            media_safety = _copy(media_repo, app, media_targets, containers, "antes de restaurar")
            undo["midia"] = {"app": app, "root": media_safety["root"],
                             "folders": [{k: t[k] for k in ("key", "kind", "source")} for t in media_targets]}
        _update(lambda s: s["journal"].update(undo=undo))
        phase("restaurando os dados")
        try:
            repo.restore(chosen["root"], pairs)
            if media_repo is not None:
                media_repo.restore(media_copy["root"], media_pairs)
        except Exception as exc:
            phase("desfazendo a restauração")
            try:
                _undo_restore(_load(), undo)
            except Exception as again:
                raise BackupError(
                    f"{exc}. Também não deu para devolver os dados de antes ({again}). O app fica parado, "
                    "e o painel tenta de novo na próxima operação ou ao reiniciar"
                ) from again
            _update(lambda s: s["journal"].update(undo=None))
            raise BackupError(f"{exc}. Os dados de antes foram devolvidos") from exc
        _update(lambda s: (s["journal"].update(undo=None), s["apps"][app]["restoring"].update(done=True)))
        warning = after(chosen) if after else ""
    finally:
        problems = _resume()
    if media_now and media_copy is None:
        # Cópia sem mídia: a mídia atual foi mantida como está.
        warning = "; ".join(w for w in (warning, "esta cópia não tem a mídia do app: a mídia atual no servidor foi mantida") if w)
    if problems:
        return f"os dados voltaram, mas o app não subiu: {problems[0]}"
    if not ids:
        return warning  # O app já estava parado.
    phase("esperando o app voltar")
    problem = wait_up(app, idle_names(app, containers))
    if problem:
        return f"os dados voltaram, mas o app não ficou de pé: {problem}. O estado anterior está no backup marcado como antes de restaurar"
    return warning

def put_back(app: str, chosen: dict, redeploy: Callable[[], str]) -> str:
    """Desfaz uma atualização: devolve os dados do backup e põe no ar a versão de antes.

    O que a versão nova gravou é descartado, por isso não se guarda uma cópia antes. Se a devolução
    falhar no meio, recover tenta de novo a partir do mesmo backup. redeploy devolve um problema ou vazio.
    """
    folders = chosen["info"]["folders"]
    repo = _repository(_load())
    repo.connect()
    containers = _containers()
    mine = {c["Id"] for c in app_folders.by_app(containers).get(app, [])}
    try:
        _stop(app, [f["path"] for f in folders], containers)
        _update(lambda s: s["journal"].update(undo={"root": chosen["root"], "folders": folders}))
        repo.restore(chosen["root"], [(f, f) for f in folders])
        _update(lambda s: s["journal"].update(undo=None))
        problem = redeploy()
        if problem:
            # Religar os containers da versão nova alteraria os dados que acabaram de voltar.
            _update(lambda s: s["journal"].update(stopped=[i for i in s["journal"]["stopped"] if i not in mine]))
    finally:
        problems = _resume()
    return problem or (problems[0] if problems else "")


def _undo_restore(state: dict, undo: dict) -> None:
    """Devolve as pastas da cópia de segurança. Diário sem o campo da mídia (gravado antes dela existir) volta só com o principal."""
    _repository(state).restore(undo["root"], [(f, f) for f in undo["folders"]])
    if undo.get("midia"):
        media = undo["midia"]
        kopia.Repository(media_location(state["settings"]["location"], media["app"]), _media_password(state, media["app"])).restore(
            media["root"], [(f, f) for f in media["folders"]])


def recover() -> None:
    """Termina o que um painel encerrado no meio deixou: desfaz a restauração parcial e religa os apps."""
    state = _load()
    journal = state["journal"] or {}
    undone, problems = False, []
    if journal:
        app = journal["app"]
        if journal.get("undo"):
            _undo_restore(state, journal["undo"])
            undone = True
        problems = _start(journal["stopped"])
    down = f". O app não voltou: {problems[0]}" if problems else ""
    # A restauração tem o próprio aviso: ela não muda a situação do último backup.
    restoring = {app: a["restoring"] for app, a in state["apps"].items() if a.get("restoring")}
    if undone:
        before = state["apps"].get(journal["app"], {})
        restoring.setdefault(journal["app"], {"from": (before.get("restored") or {}).get("from")})
    for app, marker in restoring.items():
        mine = app == journal.get("app")
        if undone and mine:
            result, message = "failed", "ela foi interrompida, e os dados de antes foram devolvidos"
        elif marker.get("done"):
            result, message = "warning", "o painel foi reiniciado antes do fim. Confira se o app abre e se está na versão certa"
        else:
            result, message = "failed", "o painel foi reiniciado antes de mudar os dados. Nada foi alterado"
        message += down if mine else ""
        _finish_restore(app, result, message, marker.get("from"))
        _log("backup", f"restauração de {app}: {message}")
    if journal and journal["app"] not in restoring:
        message = "o painel foi reiniciado durante a operação" + down
        _update_app(journal["app"], last={"state": "failed", "at": _now(), "message": message})
        _log("backup", f"{journal['app']}: {message}")


# ---------- agenda ----------

def last_slot(frequency: str, hour: int, zone: str, now: datetime) -> datetime:
    """Horário mais recente em que o backup deveria ter saído. O semanal sai no domingo."""
    local = now.astimezone(ZoneInfo(zone))
    slot = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if slot > local:
        slot -= timedelta(days=1)
    if frequency == "weekly":
        slot -= timedelta(days=(slot.weekday() + 1) % 7)
    return slot


def due(state: dict, now: datetime) -> list[str]:
    s = state["settings"]
    return [
        app for app, a in state["apps"].items()
        if FREQUENCIES.get(a.get("frequency", "off"))
        and a.get("attempted_at", 0) < last_slot(a["frequency"], s["hour"], s["timezone"], now).timestamp()
    ]


def alerts_de_texto(texto: str | None) -> list[dict]:
    """Alertas dos backups a partir do texto do app-backups.json (None: o arquivo ainda não existe)."""
    if texto is None:
        return []
    try:
        state = json.loads(texto)
    except ValueError:
        return [{"key": "backup:", "kind": "backup", "app": "", "text": "Não foi possível ler a agenda de backups"}]
    found = []
    for app, a in state.get("apps", {}).items():
        last = a.get("last") or {}
        if FREQUENCIES.get(a.get("frequency", "off")) and last.get("state") in ("failed", "warning"):
            verb = "falhou" if last["state"] == "failed" else "saiu com aviso"
            found.append({"key": f"backup:{app}", "kind": "backup", "app": app, "text": f"Backup de {app} {verb}: {last['message']}"})
    return found


def alerts() -> list[dict]:
    """Apps com agenda cujo último backup falhou ou saiu incompleto, no formato de alerts.py."""
    try:
        texto = STATE_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        texto = None
    except OSError:
        return [{"key": "backup:", "kind": "backup", "app": "", "text": "Não foi possível ler a agenda de backups"}]
    return alerts_de_texto(texto)


def paused_apps() -> set[str]:
    """Apps que a operação em andamento parou, ou vai parar."""
    with _wake:
        return {_job["app"], *_job.get("pauses", [])} if _job else set()


def _scheduler() -> None:
    # Só depois de recuperar: uma cópia nova não pode sair por cima de uma restauração pela metade.
    while True:
        try:
            host_helper.remove_leftovers()
            recover()
            _limpa_job_interrompido()
            break
        except Exception as exc:
            print(f"[backup] recuperação falhou, nova tentativa em 30 s: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(30)
    threading.Thread(target=_worker, daemon=True, name="backup-worker").start()
    while True:
        try:
            present = app_folders.by_app(_containers())
            for app in due(_load(), datetime.now(timezone.utc)):
                if app in present and not is_busy(app):
                    enqueue(app, "backup", lambda app=app: run_backup(app, "agendado"))
        except Exception as exc:
            print(f"[backup] agenda: {type(exc).__name__}: {exc}", flush=True)
        time.sleep(60)


def start(log, deploying, version) -> None:
    global _log, _deploying, _version
    _log, _deploying, _version = log, deploying, version
    threading.Thread(target=_scheduler, daemon=True, name="backup-scheduler").start()
