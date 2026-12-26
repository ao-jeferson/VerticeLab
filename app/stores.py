"""Lojas de apps além do verticelab-catalogo: lista, download, leitura e adaptação dos composes.

Cada loja é um repositório Git público. O painel baixa os arquivos direto da origem, na máquina da pessoa: nada delas
é copiado para os repositórios do VerticeLab (licenças em docs/FONTES_DA_LOJA.md). O compose de cada app é refeito
nas regras de docs/CRITERIOS.md; o que não dá para adaptar com segurança fica fora, com o motivo.
"""
import copy
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

import yaml

import app_data
import app_options

DATA = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
FILE = DATA / "stores.json"
CACHE = DATA / "stores"
LABEL = "verticelab.store"  # no container principal: de qual loja o app veio
MAIN_STORE = "selfhst"
READER = 1  # muda quando a adaptação muda: o que está guardado é lido de novo
MAX_FILE = 300_000
MAX_APPS = 3000
LIMIT = 30
TZ = os.getenv("TZ") or "America/Sao_Paulo"

DEFAULTS = [
    {"id": "umbrel", "name": "Umbrel", "url": "https://github.com/getumbrel/umbrel-apps", "license": "Não informada no repositório"},
    {"id": "runtipi", "name": "Runtipi", "url": "https://github.com/runtipi/runtipi-appstore", "license": "GPL-3.0"},
    {"id": "casaos", "name": "CasaOS", "url": "https://github.com/IceWhaleTech/CasaOS-AppStore", "license": "Apache-2.0"},
    {"id": "bigbear", "name": "BigBearCasaOS", "url": "https://github.com/bigbeartechworld/big-bear-casaos", "license": "Não informada no repositório"},
    {"id": "portainer", "name": "Portainer", "url": "https://github.com/portainer/templates", "branch": "v3", "license": "Não informada no repositório"},
    {"id": "awesome-compose", "name": "Awesome Compose", "url": "https://github.com/docker/awesome-compose", "license": "CC0-1.0"},
]
URL_RE = re.compile(r"https://(github\.com|gitlab\.com|codeberg\.org)/([A-Za-z0-9][\w.-]{0,99})/([A-Za-z0-9_][\w.-]{0,99})")
ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,60}")
IMAGE_RE = re.compile(r"[a-z0-9][A-Za-z0-9.:/_-]*(@sha256:[0-9a-f]{64})?")
ICON_RE = re.compile(r"https://[\w.-]+/[\w.~%/@+-]+")
PATTERNS = ["Apps/*/docker-compose.yml", "/*/docker-compose.yml", "/*/umbrel-app.yml", "/*/exports.sh", "apps/*/config.json",
            "apps/*/docker-compose.json", "/templates.json", "stacks/**/*.yml", "edge/**/*.yml", "/*/compose.yaml", "/*/compose.yml"]
# Só o que se entende e se sabe explicar. O resto recusa o app (REFUSED) ou é descartado (labels, logging, deploy).
KEYS = ("image", "command", "entrypoint", "environment", "user", "healthcheck", "depends_on", "cap_add", "cap_drop", "devices", "privileged",
        "shm_size", "tmpfs", "ulimits", "sysctls", "security_opt", "working_dir", "hostname", "init", "tty", "stdin_open", "stop_signal",
        "stop_grace_period", "extra_hosts", "group_add", "platform")
REFUSED = {"build": "precisa ser montado a partir do código", "env_file": "usa um arquivo de variáveis da loja", "extends": "depende de outro arquivo da loja",
           "configs": "usa arquivos da loja", "secrets": "usa arquivos da loja", "volumes_from": "usa pastas de outro container",
           "runtime": "exige um runtime próprio do Docker", "pid": "usa os processos do servidor", "ipc": "usa a memória do servidor",
           "userns_mode": "altera o isolamento do Docker", "cgroup": "altera o isolamento do Docker", "cgroup_parent": "altera o isolamento do Docker",
           "device_cgroup_rules": "altera o isolamento do Docker", "uts": "altera o isolamento do Docker"}
NOT_WEB = {21, 22, 25, 53, 389, 445, 1433, 1521, 1883, 3306, 3389, 5432, 5672, 6379, 9042, 11211, 26257, 27017}
FILE_NAME = re.compile(r"\.(conf|cfg|cnf|ya?ml|json|toml|ini|env|sh|php|sql|xml|txt|js|py|crt|key|pem|properties|template|html)$")
SECRET = re.compile(r"PASS|SECRET|TOKEN|KEY|PWD|CREDENTIAL", re.I)
VARIABLE = re.compile(r"(?<!\$)\$(?:\{(?P<braced>[A-Za-z_]\w*)(?P<rule>:?[-?+][^{}]*)?\}|(?P<plain>[A-Za-z_]\w*))")

URL, HOST, NAME, PORT = "@@URL@@", "@@HOST@@", "@@NAME@@", "@@PORT@@"
_lock = threading.Lock()


class Unfit(ValueError):
    """O app não dá para adaptar. A mensagem é o motivo."""


# ---------- Lista de lojas ----------
def read() -> list[dict]:
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))["stores"]
    except (OSError, ValueError, KeyError, TypeError):
        return [_default(MAIN_STORE), *(_default(d["id"]) for d in DEFAULTS)]


def _default(store_id: str) -> dict:
    if store_id == MAIN_STORE:
        return {"id": MAIN_STORE, "name": "selfh.st", "url": "https://github.com/ao-jeferson/verticelab-catalogo", "license": "", "enabled": True, "builtin": True}
    return {**next(d for d in DEFAULTS if d["id"] == store_id), "enabled": True, "builtin": True}


def _save(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".tmp")
    partial.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    partial.replace(path)


def get(store_id: str) -> dict:
    found = next((s for s in read() if s["id"] == store_id), None)
    if not found:
        raise KeyError(store_id)
    return found


def set_enabled(store_id: str, enabled: bool) -> dict:
    with _lock:
        items = read()
        store = next((s for s in items if s["id"] == store_id), None)
        if not store:
            raise KeyError(store_id)
        store["enabled"] = enabled
        _save(FILE, {"stores": items})
        return store


def remove(store_id: str) -> dict:
    """Tira a loja da lista. Os apps instalados por ela continuam no servidor."""
    if store_id == MAIN_STORE:
        raise ValueError("A loja selfh.st não pode ser excluída. Para não usá-la, desative.")
    with _lock:
        items = read()
        store = next((s for s in items if s["id"] == store_id), None)
        if not store:
            raise KeyError(store_id)
        _save(FILE, {"stores": [s for s in items if s is not store]})
        (CACHE / f"{store_id}.json").unlink(missing_ok=True)
        return store


def restore() -> list[str]:
    """Traz de volta as lojas padrão que foram excluídas."""
    with _lock:
        items = read()
        have = {s["id"] for s in items}
        missing = [_default(d["id"]) for d in DEFAULTS if d["id"] not in have]
        _save(FILE, {"stores": items + missing})
        return [s["name"] for s in missing]


def add(url: str) -> dict:
    match = URL_RE.fullmatch(url.strip().rstrip("/").removesuffix(".git"))
    if not match or ".." in url:
        raise ValueError("Use o endereço de um repositório público do GitHub, GitLab ou Codeberg, como https://github.com/usuario/loja.")
    with _lock:
        items = read()
        if any(s["url"].lower() == match[0].lower() for s in items):
            raise ValueError("Esta loja já está na lista.")
        if len(items) >= LIMIT:
            raise ValueError(f"O painel aceita até {LIMIT} lojas.")
        base = re.sub(r"[^a-z0-9-]+", "-", f"{match[2]}-{match[3]}".lower()).strip("-")[:50]
        store_id, n = base, 2
        while any(s["id"] == store_id for s in items):
            store_id, n = f"{base}-{n}", n + 1
        store = {"id": store_id, "name": f"{match[2]}/{match[3]}", "url": match[0], "license": "", "enabled": True, "builtin": False}
        _save(FILE, {"stores": [*items, store]})
        return store


# ---------- Download ----------
def _git(args: list[str], cwd: Path | None = None) -> str:
    # Sem links simbólicos: um repositório mal-intencionado não faz o painel ler arquivos do servidor.
    cmd = ["git", "-c", "core.symlinks=false", "-c", "core.hooksPath=/dev/null", *args]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300, env=env)
    except subprocess.TimeoutExpired:
        raise ValueError("O download demorou demais.")
    if r.returncode:
        raise ValueError((r.stderr.strip().splitlines() or ["o Git falhou"])[-1][:200])
    return r.stdout


def cached(store_id: str) -> dict:
    try:
        return json.loads((CACHE / f"{store_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"apps": [], "skipped": [], "commit": "", "checked_at": None, "reader": READER}


def refresh(store: dict) -> dict:
    """Baixa a loja se ela mudou. O que já estava guardado continua valendo se algo falhar."""
    old, branch = cached(store["id"]), store.get("branch")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    head = _git(["ls-remote", "--", store["url"], f"refs/heads/{branch}" if branch else "HEAD"]).split("\t")[0].strip()
    if not head:
        raise ValueError("O repositório está vazio.")
    if head == old["commit"] and old.get("reader") == READER:
        data = {**old, "checked_at": now}
    else:
        with tempfile.TemporaryDirectory(prefix="verticelab-loja-") as tmp:
            root = Path(tmp) / "repo"
            _git(["clone", "--quiet", "--depth", "1", "--filter=blob:none", "--no-checkout", *(["--branch", branch] if branch else []), "--", store["url"], str(root)])
            _git(["sparse-checkout", "set", "--no-cone", *PATTERNS], root)
            _git(["checkout", "--quiet"], root)
            files = set(_git(["ls-tree", "-r", "-z", "--name-only", "HEAD"], root).split("\0")) - {""}
            apps, skipped = read_repo(root, files, store)
            shutil.rmtree(root, ignore_errors=True)
        if not apps:
            raise ValueError("Nenhum app deste repositório pode ser instalado pelo painel. Os formatos aceitos são CasaOS, Umbrel, Runtipi, Portainer e pastas com compose.yaml.")
        if len(apps) < len(old["apps"]) / 2 and old.get("reader") == READER:
            raise ValueError(f"A loja nova tem só {len(apps)} apps, contra {len(old['apps'])}. A cópia anterior continua em uso.")
        data = {"apps": apps, "skipped": skipped, "commit": head, "checked_at": now, "reader": READER}
    if any(s["id"] == store["id"] for s in read()):  # pode ter sido excluída durante o download
        _save(CACHE / f"{store['id']}.json", data)
    return data


# ---------- Leitura ----------
class _Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    pass


def _yaml(path: Path) -> dict:
    text = _text(path)
    # Âncoras encadeadas crescem sem limite quando o arquivo é escrito por extenso.
    if len(re.findall(r"(?m)(?:^|[\s\[,:-])\*[A-Za-z_]", text)) > 30:
        raise Unfit("o arquivo tem âncoras demais")
    data = yaml.load(text, Loader=_Loader)  # noqa: S506 (herda do SafeLoader)
    if not isinstance(data, dict):
        raise Unfit("o arquivo não é um compose")
    return data


def _text(path: Path) -> str:
    if not path.is_file() or path.is_symlink():
        raise Unfit("falta o arquivo do app")
    if path.stat().st_size > MAX_FILE:
        raise Unfit("o arquivo é grande demais")
    return path.read_text(encoding="utf-8", errors="replace")


def read_repo(root: Path, files: set[str], store: dict) -> tuple[list[dict], list[dict]]:
    """(apps, recusados), na ordem do repositório. O formato vem dos arquivos, não de uma escolha da pessoa."""
    folders = lambda pattern: sorted({m[1] for f in files if (m := re.fullmatch(pattern, f))}, key=str.lower)  # noqa: E731
    if names := folders(r"Apps/([^/]+)/docker-compose\.yml"):
        jobs = [(n, lambda n=n: _casaos(root, n)) for n in names]
    elif names := folders(r"([^/]+)/umbrel-app\.yml"):
        jobs = [(n, lambda n=n: _umbrel(root, n, files)) for n in names]
    elif names := folders(r"apps/([^/]+)/config\.json"):
        jobs = [(n, lambda n=n: _runtipi(root, n, store)) for n in names]
    elif "templates.json" in files:
        data = json.loads(_text(root / "templates.json"))
        items = data.get("templates") if isinstance(data, dict) else data
        jobs = [(str(t.get("title")), lambda t=t: _portainer(root, t)) for t in items or [] if isinstance(t, dict)]
    else:
        jobs = [(n, lambda n=n: _compose(root, n)) for n in folders(r"([^/]+)/(?:docker-)?compose\.ya?ml")]
    apps, skipped, seen = [], [], set()
    for name, job in jobs[:MAX_APPS]:
        try:
            app = adapt(job(), files, f"{store['url']}/")
            if app["id"] not in seen:
                seen.add(app["id"])
                apps.append(app)
        except Unfit as exc:
            skipped.append({"name": name[:80], "reason": str(exc)})
        except (yaml.YAMLError, ValueError, TypeError, AttributeError, KeyError, IndexError, OSError, RecursionError):
            skipped.append({"name": name[:80], "reason": "o arquivo tem um formato que o painel não conhece"})
    return apps, skipped


def _by_language(value) -> str:
    if isinstance(value, dict):
        lower = {str(k).lower(): v for k, v in value.items()}
        value = lower.get("en_us") or next(iter(lower.values()), "")
    return str(value or "")


def _casaos(root: Path, folder: str) -> dict:
    data = _yaml(root / "Apps" / folder / "docker-compose.yml")
    info, services = data.get("x-casaos") or {}, data.get("services") or {}
    main = info.get("main") if info.get("main") in services else next(iter(services), None)
    if str(info.get("scheme") or "").lower() == "https":
        raise Unfit("só abre em HTTPS")
    wanted = str(info.get("port_map") or "")
    ports = [_port(p) for p in (services.get(main) or {}).get("ports") or []]
    host = (services.get(main) or {}).get("network_mode") == "host"
    port = wanted if host else next((c for h, c, _ in ports if h == wanted), None) or next((c for _, c, p in ports if p == "tcp"), None)
    name = _by_language(info.get("title")) or folder
    return {
        "id": re.sub(r"^big-?bear-?", "", folder.lower()), "name": re.sub(r"(?i)^big ?bear\s+", "", name), "services": services, "main": main, "port": port,
        "volumes": data.get("volumes"), "tags": [str(info.get("category") or "")], "summary": _by_language(info.get("tagline")) or _by_language(info.get("description")),
        "icon": info.get("icon"), "arch": info.get("architectures"), "folder": f"Apps/{folder}", "page": f"Apps/{folder}",
        "known": {"AppID": "@@ID@@", "PUID": "1000", "PGID": "1000", "TZ": TZ},
        "notes": [_by_language((info.get("tips") or {}).get("before_install"))],
    }


def _umbrel(root: Path, folder: str, files: set[str]) -> dict:
    info, data = _yaml(root / folder / "umbrel-app.yml"), _yaml(root / folder / "docker-compose.yml")
    if info.get("dependencies"):
        raise Unfit("depende de outro app do Umbrel")
    if info.get("disabled") or info.get("deprecated"):
        raise Unfit("foi desativado na loja")
    if any(f.startswith(f"{folder}/hooks/") for f in files):
        raise Unfit("precisa de um script do Umbrel")
    services = dict(data.get("services") or {})
    proxy = dict(e.split("=", 1) if isinstance(e, str) else e for e in _env((services.pop("app_proxy", None) or {}).get("environment")).items())
    exported = {}
    if f"{folder}/exports.sh" in files:
        exported = dict(re.findall(r'(?m)^export (\w+)=["\']?([\w.:-]+)["\']?\s*$', _text(root / folder / "exports.sh")))
    host, port, main = str(proxy.get("APP_HOST") or ""), str(proxy.get("APP_PORT") or ""), None
    port = VARIABLE.sub(lambda m: exported.get(m["braced"] or m["plain"], m[0]), port)
    main = next((n for n in services if host in (n, f"{folder}_{n}_1", (services[n] or {}).get("container_name"))), None)
    if main is None:
        entries = [(n, *_port(p)) for n, s in services.items() for p in s.get("ports") or []]
        main, port = next(((n, c) for n, h, c, _ in entries if h == str(info.get("port"))), (None, None))
    if main is None:
        raise Unfit("não informa qual serviço abre no navegador")
    notes, attention = [], []
    if str(proxy.get("PROXY_AUTH_ADD", "true")).lower() != "false":
        attention.append("No Umbrel, este app fica atrás do login do próprio Umbrel. Confira se ele tem senha própria antes de abrir para a internet.")
    if info.get("defaultPassword"):
        attention.append(f"O app vem com o usuário {info.get('defaultUsername') or 'padrão'} e uma senha igual para todos: {info['defaultPassword']}. Troque no primeiro acesso.")
    elif info.get("defaultUsername"):
        notes.append(f"Usuário do primeiro acesso: {info['defaultUsername']}.")
    root_dir = "@@DIR@@"
    return {
        "id": folder.lower(), "name": info.get("name"), "services": services, "main": main, "port": port, "volumes": data.get("volumes"),
        "tags": [str(info.get("category") or "")], "summary": info.get("tagline"), "version": info.get("version"), "folder": folder, "page": folder,
        "icon": f"https://raw.githubusercontent.com/getumbrel/umbrel-apps-gallery/master/{folder}/icon.svg", "notes": notes, "attention": attention,
        "known": {"PUID": "1000", "PGID": "1000", "TZ": TZ, "APP_ID": "@@ID@@", "DEVICE_HOSTNAME": NAME, "DEVICE_DOMAIN_NAME": NAME, "APP_DOMAIN": NAME,
                  "APP_PROXY_PORT": PORT, **exported, "APP_DATA_DIR": root_dir, "UMBREL_ROOT": f"{root_dir}/umbrel"},
        "web_port": str(info.get("port") or ""), "owner": "1000:1000", "alias": f"{folder}_%s_1",
        "fields": [{"name": "APP_PASSWORD", "label": "Senha do app", "generate": "text"}, {"name": "APP_SEED", "label": "Chave interna do app", "generate": "hex64"}],
    }


def _runtipi(root: Path, folder: str, store: dict) -> dict:
    base = root / "apps" / folder
    info = json.loads(_text(base / "config.json"))
    if not info.get("available", True) or info.get("deprecated"):
        raise Unfit("foi desativado na loja")
    if info.get("no_gui"):
        raise Unfit("não abre no navegador")
    if info.get("https"):
        raise Unfit("só abre em HTTPS")
    raw = json.loads(_text(base / "docker-compose.json")).get("services") or []
    raw = [{"name": k, **v} for k, v in raw.items()] if isinstance(raw, dict) else raw
    names = {"command": "command", "entrypoint": "entrypoint", "user": "user", "networkMode": "network_mode", "privileged": "privileged", "capAdd": "cap_add",
             "capDrop": "cap_drop", "stopGracePeriod": "stop_grace_period", "tty": "tty", "stdinOpen": "stdin_open", "devices": "devices", "hostname": "hostname",
             "securityOpt": "security_opt", "sysctls": "sysctls", "ulimits": "ulimits", "shmSize": "shm_size", "workingDir": "working_dir",
             "stopSignal": "stop_signal", "pid": "pid", "extraHosts": "extra_hosts", "image": "image", "environment": "environment"}
    services, main, port = {}, None, None
    for item in raw:
        service = {names[k]: v for k, v in item.items() if k in names}
        service["volumes"] = [f"{v['hostPath']}:{v['containerPath']}{':ro' if v.get('readOnly') else ''}" for v in item.get("volumes") or []]
        service["ports"] = [f"{p['hostPort']}:{p['containerPort']}{'/udp' if p.get('udp') and not p.get('tcp') else ''}" for p in item.get("addPorts") or []]
        depends = item.get("dependsOn") or []
        service["depends_on"] = depends
        if check := item.get("healthCheck"):
            service["healthcheck"] = {{"startPeriod": "start_period"}.get(k, k): v for k, v in check.items() if k in ("test", "interval", "timeout", "retries", "startPeriod")}
        services[item["name"]] = service
        if item.get("isMain") or len(raw) == 1:
            main, port = item["name"], item.get("internalPort") or info.get("port")
    fields = []
    for f in info.get("form_fields") or []:
        kind, default = f.get("type"), f.get("default")
        field = {"name": f.get("env_variable"), "label": f.get("label"), "hint": f.get("hint"), "required": bool(f.get("required")),
                 "default": "" if default is None else str(default).lower() if isinstance(default, bool) else str(default)}
        if kind == "random":
            field["generate"] = "hex64" if f.get("encoding") == "hex" else "text"
        fields.append(field)
    source = store["url"].replace("https://github.com/", "https://raw.githubusercontent.com/")
    return {
        "id": folder.lower(), "name": info.get("name"), "services": services, "main": main, "port": port, "tags": info.get("categories") or [],
        "summary": info.get("short_desc"), "version": info.get("version"), "arch": info.get("supported_architectures"), "folder": f"apps/{folder}", "page": f"apps/{folder}",
        "icon": f"{source}/HEAD/apps/{folder}/metadata/logo.jpg" if source != store["url"] else "", "fields": fields,
        "known": {"APP_DATA_DIR": "@@DIR@@", "ROOT_FOLDER_HOST": "@@DIR@@", "TZ": TZ, "APP_DOMAIN": HOST, "APP_HOST": NAME, "APP_PROTOCOL": "http",
                  "APP_PORT": PORT, "APP_ID": "@@ID@@", "UID": "1000", "GID": "1000", "PUID": "1000", "PGID": "1000"},
    }


def _portainer(root: Path, item: dict) -> dict:
    kind = {"container": 1, "stack": 3}.get(item.get("type"), item.get("type"))
    if item.get("platform") == "windows":
        raise Unfit("é só para Windows")
    fields = []
    for e in item.get("env") or []:
        default = e.get("default", e.get("set"))
        options = e.get("select") or []
        default = next((o.get("value") for o in options if o.get("default")), options[0].get("value")) if options else default
        fields.append({"name": e["name"], "label": e.get("label"), "hint": e.get("description"), "default": "" if default is None else str(default),
                       "required": default is None, "preset": bool(e.get("preset") or "set" in e)})
    app = {"id": re.sub(r"[^a-z0-9]+", "-", str(item["title"]).lower()).strip("-"), "name": item["title"], "tags": item.get("categories") or [],
           "summary": item.get("description"), "icon": item.get("logo"), "notes": [re.sub(r"<[^>]+>", "", str(item.get("note") or ""))], "page": "", "folder": "stacks",
           "known": {f["name"]: f["default"] for f in fields if f["preset"]}, "fields": [f for f in fields if not f["preset"]]}
    if kind == 1:
        ports = item.get("ports") or []
        volumes = [f"{v['bind']}:{v['container']}{':ro' if v.get('readonly') else ''}" if v.get("bind") else v["container"] for v in item.get("volumes") or []]
        service = {"image": item["image"], "environment": {f["name"]: f"${{{f['name']}}}" for f in fields}, "ports": ports, "volumes": volumes,
                   "command": item.get("command"), "privileged": item.get("privileged"), "network_mode": item.get("network")}
        return {**app, "services": {"app": service}, "main": "app", "port": next((c for _, c, p in map(_port, ports) if p == "tcp"), None)}
    repo = item.get("repository") or {}
    if kind != 3 or repo.get("url") != "https://github.com/portainer/templates":
        raise Unfit("precisa do Docker Swarm" if kind == 2 else "o compose está em outro repositório")
    path = str(repo.get("stackfile"))
    if not re.fullmatch(r"[\w-]+(/[\w.-]+)+\.yml", path) or ".." in path:
        raise Unfit("falta o arquivo do app")
    data = _yaml(root / path)
    return {**app, "services": data.get("services") or {}, "volumes": data.get("volumes"), "folder": str(Path(path).parent), "page": path, **_first_web(data)}


def _compose(root: Path, folder: str) -> dict:
    path = next(p for n in ("compose.yaml", "compose.yml", "docker-compose.yml", "docker-compose.yaml") if (p := root / folder / n).is_file())
    data = _yaml(path)
    found = _first_web(data)
    image = str((data["services"][found["main"]] or {}).get("image") or "").split("@")[0].rsplit("/", 1)[-1].split(":")[0]
    return {"id": folder.lower(), "name": folder.replace("-", " ").title(), "services": data["services"], "volumes": data.get("volumes"),
            "folder": folder, "page": folder, "known": {"TZ": TZ}, "same_as": [image], **found}


def _first_web(data: dict) -> dict:
    for name, service in (data.get("services") or {}).items():
        for item in (service or {}).get("ports") or []:
            _, container, protocol = _port(item)
            if protocol == "tcp" and container and container.isdigit() and int(container) not in NOT_WEB:
                return {"main": name, "port": container}
    raise Unfit("não abre no navegador")


# ---------- Adaptação ----------
def _port(item) -> tuple[str, str, str]:
    """(porta do servidor, porta do container, protocolo), como texto."""
    if isinstance(item, dict):
        return str(item.get("published") or ""), str(item.get("target") or ""), str(item.get("protocol") or "tcp")
    text, _, protocol = str(item).partition("/")
    # A porta pode vir como ${PORTA:-8080}: os dois-pontos de dentro não separam nada.
    parts = re.findall(r"(?:\$\{[^}]*\}|[^:])+", text)
    return parts[-2] if len(parts) > 1 else "", parts[-1] if parts else "", protocol or "tcp"


def _env(raw) -> dict[str, str]:
    if isinstance(raw, dict):
        pairs = raw.items()
    else:
        pairs = [(e["key"], e.get("value")) if isinstance(e, dict) else (str(e).split("=", 1) + [None])[:2] for e in raw or []]
    return {str(k): "" if v is None else str(v).lower() if isinstance(v, bool) else str(v) for k, v in pairs}


def _walk(node, fn):
    if isinstance(node, dict):
        return {str(k): _walk(v, fn) for k, v in node.items()}
    if isinstance(node, list):
        return [_walk(v, fn) for v in node]
    return fn(node) if isinstance(node, str) else node


def _known(text: str, values: dict[str, str]) -> str:
    return VARIABLE.sub(lambda m: values[n] if (n := m["braced"] or m["plain"]) in values else m[0], text)


def _address(text: str, web_port: str) -> str:
    """O endereço com que a loja abriria o app vira o endereço de verdade, conhecido só ao publicar."""
    text = re.sub(rf"{NAME}:(?:{PORT}{f'|{re.escape(web_port)}(?![0-9])' if web_port else ''})", HOST, text)
    return re.sub(rf"https?://(?:{HOST}|{NAME}(?!:))", URL, text)


def _folder(source: str, base: str, named: dict, declared: dict) -> str:
    """Pasta do servidor para um volume. Tudo que é do app fica em /srv/stacks/<app>."""
    if source.startswith("/DATA/"):
        source = base + "/" + re.sub(rf"^AppData/(?:{re.escape(base.rsplit('/', 1)[-1])}/?)?", "", source[6:], flags=re.I)
    elif source.startswith(("./", "../")) or source == ".":
        source = f"{base}/{source}"
    elif not source.startswith("/"):
        if not re.fullmatch(r"[A-Za-z0-9][\w.-]*", source):
            raise Unfit("usa uma pasta que o painel não reconhece")
        if (declared.get(source) or {}).get("driver_opts") or (declared.get(source) or {}).get("external"):
            raise Unfit("usa um volume especial do Docker")
        source = named.setdefault(source, f"{base}/{source}")
    clean = os.path.normpath(source)
    if source.startswith(base) and not clean.startswith(base + "/"):
        raise Unfit("usa a pasta inteira do app ou uma fora dela")
    return clean


def adapt(raw: dict, files: set[str], source: str) -> dict:
    """O app no formato do painel. `services` já é o compose pronto, sem o que só se sabe ao publicar (rede, endereço)."""
    app_id = re.sub(r"[^a-z0-9._-]+", "-", str(raw["id"]).lower()).strip("-._")
    if not ID_RE.fullmatch(app_id) or app_id.startswith("verticelab"):
        raise Unfit("o nome não serve para um container")
    base, original, main = f"{app_data.STACKS_DIR}/{app_id}", raw["services"], raw["main"]
    if not isinstance(original, dict) or main not in original:
        raise Unfit("não informa o serviço principal")
    values = {k: str(v).replace("@@DIR@@", base).replace("@@ID@@", app_id) for k, v in raw["known"].items()}
    port = _known(str(raw.get("port") or ""), values)
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise Unfit("não informa a porta")
    if int(port) in NOT_WEB:
        raise Unfit("não abre no navegador")
    names = {n: app_id if n == main else re.sub(r"[^a-z0-9._-]+", "-", n.lower()) for n in original}
    names = {n: v if n == main or v.startswith(f"{app_id}-") else f"{app_id}-{v}" for n, v in names.items()}
    if len(set(names.values())) != len(names):
        raise Unfit("tem dois serviços com o mesmo nome")

    named, owners, services, targets, weak = {}, {}, {}, [], []
    for name, service in original.items():
        service = _walk(copy.deepcopy(service), lambda t: _address(_known(t, values), raw.get("web_port") or ""))
        for key, reason in REFUSED.items():
            if service.get(key):
                raise Unfit(reason)
        image = str(service.get("image") or "")
        if not IMAGE_RE.fullmatch(image):
            raise Unfit("não tem uma imagem pronta" if not image else "a imagem depende de uma variável")
        out = {k: service[k] for k in KEYS if service.get(k) not in (None, "", [], {}, False)}
        out["image"] = image if "@" in image or ":" in image.rsplit("/", 1)[-1] else f"{image}:latest"
        env = _env(service.get("environment"))
        if env:
            out["environment"] = env
        weak += [k for k, v in env.items() if v and SECRET.search(k) and "$" not in v and "/" not in v and "@@" not in v and len(v) > 3 and v.lower() not in ("true", "false", "none", "null")]
        restart = str(service.get("restart") or "")
        out["restart"] = restart if restart == "no" or restart.startswith("on-failure") and name != main else "unless-stopped"
        depends = service.get("depends_on")
        if depends:
            if any(d not in names for d in depends):
                raise Unfit("depende de um serviço que não está no arquivo")
            out["depends_on"] = {names[d]: v for d, v in depends.items()} if isinstance(depends, dict) else [names[d] for d in depends]
        out["container_name"] = names[name]
        for key in ("command", "entrypoint"):
            if isinstance(out.get(key), list):
                out[key] = [str(x) for x in out[key]]
        if isinstance((out.get("healthcheck") or {}).get("test"), list):
            out["healthcheck"]["test"] = [str(x) for x in out["healthcheck"]["test"]]

        mode = service.get("network_mode")
        if mode == "host":
            out["network_mode"] = "host"
        elif mode not in (None, "", "bridge", "default"):
            raise Unfit("usa a rede de outro container")
        elif len(original) > 1:
            aliases = {name, service.get("container_name"), service.get("hostname"), raw["alias"] % name if raw.get("alias") else None}
            extra = sorted(a for a in aliases if a and a != names[name] and re.fullmatch(r"[\w.-]+", str(a)))
            out["networks"] = {"default": {"aliases": extra} if extra else {}}

        ports = []
        for item in service.get("ports") or []:
            host, container, protocol = _port(item)
            if mode == "host" or (name == main and container == port) or PORT in f"{host}{container}":
                continue
            if not re.fullmatch(r"\d+(-\d+)?", container) or not re.fullmatch(r"(\d+(-\d+)?)?", host):
                raise Unfit("a porta depende de uma variável")
            ports.append(f"{host or container}:{container}{'/udp' if protocol == 'udp' else ''}")
        if ports:
            out["ports"] = list(dict.fromkeys(ports))

        volumes = []
        for item in service.get("volumes") or []:
            if isinstance(item, dict) and item.get("type") == "tmpfs":
                out.setdefault("tmpfs", []).append(str(item["target"]))
                continue
            host, target, read_only = app_options.mount(item)
            target = target.rstrip("/") or target
            if not target.startswith("/"):
                raise Unfit("usa uma pasta que o painel não reconhece")
            # Volume sem nome some com o container: ganha uma pasta do servidor.
            host = _folder(host or f"{names[name]}-{target.strip('/').replace('/', '-')}", base, named, raw.get("volumes") or {})
            own = host.startswith(base + "/")
            if own:
                inside = f"{raw['folder']}/{host[len(base) + 1:]}"
                if any((f == inside or f.startswith(inside + "/")) and not f.endswith((".gitkeep", ".gitignore")) for f in files) or FILE_NAME.search(target):
                    raise Unfit("usa arquivos de configuração da loja")
                user = raw.get("owner") or str(service.get("user") or "")
                if re.fullmatch(r"\d+(:\d+)?", user):
                    owners[host] = user
            elif name == main and host != "/var/run/docker.sock" and "$" in host:
                raise Unfit("a pasta depende de uma variável")
            if name == main and own:
                targets.append(target)
            volumes.append(f"{host}:{target}{':ro' if read_only else ''}")
        if volumes:
            out["volumes"] = volumes
        services[names[name]] = out

    services = {app_id: services.pop(app_id), **services}
    services, fields = _fields(services, raw.get("fields") or [])
    attention = [str(a)[:400] for a in raw.get("attention") or []]
    if weak:
        attention.append(f"O arquivo da loja traz senhas iguais para todo mundo em {', '.join(dict.fromkeys(weak))}. Troque antes de publicar, na aba YAML, em todos os lugares em que aparecem.")
    icon = str(raw.get("icon") or "")
    return {
        "id": app_id, "name": str(raw.get("name") or app_id)[:100], "tags": [str(t)[:40] for t in raw["tags"]] if raw.get("tags") else [],
        "summary": re.sub(r"\s+", " ", str(raw.get("summary") or "")).strip()[:600], "icon": icon if ICON_RE.fullmatch(icon) else "",
        "version": str(raw.get("version") or "")[:60], "image": services[app_id]["image"], "port": int(port), "volumes": targets, "services": services,
        "fields": fields, "notes": [n.strip()[:600] for n in raw.get("notes") or [] if n and n.strip()], "attention": attention, "owners": owners,
        "arch": [str(a) for a in raw["arch"]] if isinstance(raw.get("arch"), list) else [], "page": f"{source}{'tree' if raw.get('page') else ''}/HEAD/{raw.get('page') or ''}".replace("//HEAD/", "/"),
        "same_as": raw.get("same_as") or [],
    }


def _fields(services: dict, declared: list[dict]) -> tuple[dict, list[dict]]:
    """Valores que a pessoa informa. Variável sem dono recusa o app: ele subiria sem algo de que precisa."""
    known, used = {f["name"]: f for f in declared if f.get("name")}, []

    def mark(text: str) -> str:
        def one(m):
            name, rule = m["braced"] or m["plain"], m["rule"] or ""
            field = known.get(name)
            if field is None:
                if rule[-1:] and "-" in rule[:2]:
                    return m[0]
                raise Unfit(f"precisa da variável {name}, que a loja não explica")
            if field not in used:
                used.append(field)
            return f"${{{name}:?}}" if field.get("required") or field.get("generate") else f"${{{name}:-{rule.lstrip(':-') if '-' in rule[:2] else ''}}}"
        return VARIABLE.sub(one, text)

    services = _walk(services, mark)
    return services, [{
        "name": f["name"], "label": str(f.get("label") or f["name"])[:120], "hint": str(f.get("hint") or "")[:300], "default": str(f.get("default") or "")[:300],
        "required": bool(f.get("required") or f.get("generate")), "generate": f.get("generate") or "", "secret": bool(f.get("generate") or SECRET.search(f["name"])),
    } for f in used]


# ---------- Uso ----------
def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def machine() -> str:
    return {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())


def merge(base: dict[str, dict]) -> tuple[dict[str, dict], dict[str, dict]]:
    """(apps das lojas ligadas, contagem de cada loja). Um app que outra loja acima já tem não se repete.

    `base`: apps do verticelab-catalogo, vazio se ele estiver desativado.
    """
    seen = {norm(k) for ref, a in base.items() for k in (ref, a["name"])}
    apps, stats = {}, {}
    for store in read():
        if store["id"] == MAIN_STORE:
            continue
        data, shown = cached(store["id"]), 0
        for app in data["apps"] if store["enabled"] and data.get("reader") == READER else []:
            keys = {norm(k) for k in (app["id"], app["name"], *app["same_as"])} - {""}
            if keys & seen:
                continue
            seen |= keys
            shown += 1
            apps[app["id"]] = {**app, "store": store["id"], "store_name": store["name"]}
        stats[store["id"]] = {"total": len(data["apps"]), "shown": shown, "skipped": len(data["skipped"]), "checked_at": data["checked_at"]}
    return apps, stats


def warnings(app: dict) -> list[str]:
    """O que a pessoa precisa saber antes de instalar. Com aviso, o app não entra na instalação em lote."""
    out = list(app["attention"])
    if app["arch"] and machine() not in app["arch"]:
        out.append(f"A loja informa suporte só a {', '.join(app['arch'])}, e este servidor é {machine()}. O app pode não iniciar.")
    return out


def compose(app: dict, labels: list[str], web: bool, host_port: int | None) -> str:
    """docker-compose.yml do app. `web`: há domínio, e o Traefik leva até ele; sem domínio, abre em host_port."""
    services = copy.deepcopy(app["services"])
    main = services[app["id"]]
    main["labels"] = [f"{LABEL}={app['store']}"]
    head: dict = {}
    if main.get("network_mode") != "host":
        head = {"networks": {"proxy": {"external": True}}}
        main["networks"] = {**main.get("networks", {}), "proxy": {}}
        if web:
            main["labels"] += labels
        else:
            main["ports"] = [f"{host_port}:{app['port']}", *main.get("ports", [])]

    class Dumper(yaml.SafeDumper):
        def ignore_aliases(self, data):
            return True

        def increase_indent(self, flow=False, indentless=False):
            return super().increase_indent(flow, False)

    text = yaml.dump({**head, "services": services}, Dumper=Dumper, sort_keys=False, allow_unicode=True, width=1000)
    return f"# {app['name']}, da loja {re.sub(r'[^ -~À-ÿ]', '', app['store_name'])}, adaptado pelo VerticeLab.\n# Original: {app['page']}\n{text}"


def fill_address(text: str, url: str) -> str:
    host = url.split("://", 1)[-1]
    name, _, port = host.partition(":")
    for token, value in ((URL, url), (HOST, host), (NAME, name), (PORT, port or ("443" if url.startswith("https") else "80"))):
        text = text.replace(token, value)
    return text


def needs_address(text: str) -> bool:
    return any(t in text for t in (URL, HOST, NAME, PORT))
