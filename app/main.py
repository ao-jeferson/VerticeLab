import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Optional

import docker
import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

app = FastAPI(title="VerticeLab")

DOMAIN = os.getenv("DOMAIN", "seudominio.com")
GIT_REPO_URL = os.getenv("GIT_REPO_URL", "")
GIT_BRANCH = os.getenv("GIT_BRANCH", "main")
GIT_USER_NAME = os.getenv("GIT_USER_NAME", "VerticeLab")
GIT_USER_EMAIL = os.getenv("GIT_USER_EMAIL", "verticelab@localhost")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
TRAEFIK_API_URL = os.getenv("TRAEFIK_API_URL", "http://verticelab-traefik:8080")
REPO_DIR = Path("/tmp/verticelab-gitops")
CATALOG_FILE = Path("data/selfhst-index.json")

FEATURED_DEFAULTS = {
    "jellyfin": {"image": "lscr.io/linuxserver/jellyfin:latest", "port": 8096},
    "nextcloud": {"image": "nextcloud:latest", "port": 80},
    "vaultwarden": {"image": "vaultwarden/server:latest", "port": 80},
    "paperless-ngx": {"image": "ghcr.io/paperless-ngx/paperless-ngx:latest", "port": 8000},
    "uptime-kuma": {"image": "louislam/uptime-kuma:1", "port": 3001},
    "it-tools": {"image": "corentinth/it-tools:latest", "port": 80},
    "homepage": {"image": "ghcr.io/gethomepage/homepage:latest", "port": 3000},
    "n8n": {"image": "docker.n8n.io/n8nio/n8n:latest", "port": 5678},
}


CATALOG_PERSISTENT_CACHE = Path("/tmp/verticelab-catalog-cache.json")

CATEGORY_RULES = {
    "Mídia": ["jellyfin", "plex", "emby", "navidrome", "calibre", "audiobook", "metube", "pinchflat", "immich", "photo", "music", "video", "media", "kavita", "komga"],
    "Downloads & *Arr": ["sonarr", "radarr", "lidarr", "readarr", "prowlarr", "bazarr", "qbittorrent", "transmission", "sabnzbd", "nzbget", "seerr", "overseerr", "jellyseerr"],
    "IA & LLMs": ["ollama", "open-webui", "libretranslate", "comfyui", "stable-diffusion", "whisper", "localai", "litellm", "ai", "llm"],
    "Produtividade": ["nextcloud", "paperless", "joplin", "trilium", "wekan", "planka", "tasks", "note", "wiki", "bookstack", "outline", "affine", "doc", "office", "calendar"],
    "Segurança": ["vaultwarden", "bitwarden", "authelia", "authentik", "keycloak", "fail2ban", "crowdsec", "vpn", "wireguard", "tailscale", "auth", "pass"],
    "Monitoramento": ["uptime", "grafana", "prometheus", "beszel", "dozzle", "netdata", "glance", "watchyourlan", "monitor", "status", "alert", "speedtest"],
    "Rede/DNS": ["traefik", "caddy", "nginx", "pihole", "adguard", "cloudflared", "dns", "proxy", "unbound"],
    "Backup & Storage": ["kopia", "restic", "duplicati", "syncthing", "rclone", "filebrowser", "minio", "s3", "nas", "backup"],
    "Desenvolvimento & Git": ["gitea", "forgejo", "gitlab", "github", "code-server", "vscode", "jenkins", "drone", "woodpecker", "it-tools", "portainer", "dockge"],
    "Banco de Dados": ["postgres", "mariadb", "mysql", "mongo", "redis", "sqlite", "phpmyadmin", "pgadmin", "adminer", "nocodb", "baserow"],
    "Automação": ["n8n", "home-assistant", "homeassistant", "node-red", "changedetection", "cron", "komodo", "renovate", "ntfy", "gotify"],
    "Utilitários": ["librespeed", "pairdrop", "searxng", "linkwarden", "archivebox", "shlink", "yourls", "stirling-pdf"],
}


def _categorize_app(ref: str, name: str, raw_tags: list[str]) -> str:
    text = f"{ref} {name} {' '.join(raw_tags)}".lower()
    for cat, keywords in CATEGORY_RULES.items():
        if any(k in text for k in keywords):
            return cat
    return "Outros"


def _load_catalog(force_rebuild: bool = False) -> list[dict]:
    if not CATALOG_FILE.exists():
        return []
    current_hash = hashlib.sha256(CATALOG_FILE.read_bytes()).hexdigest()
    if not force_rebuild and CATALOG_PERSISTENT_CACHE.exists():
        try:
            cached = json.loads(CATALOG_PERSISTENT_CACHE.read_text(encoding="utf-8"))
            if cached.get("hash") == current_hash and isinstance(cached.get("apps"), list):
                return cached["apps"]
        except Exception:
            pass

    raw = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("icons", raw.get("apps", []))
    apps = []
    for item in items:
        if isinstance(item, str):
            ref = item
            name = item.replace("-", " ").title()
            tags = []
        elif isinstance(item, list) and item:
            ref = str(item[0]).lower().replace(" ", "-")
            name = str(item[0])
            tags = []
        elif isinstance(item, dict):
            ref = item.get("Reference") or item.get("id") or item.get("Name", "").lower().replace(" ", "-")
            name = item.get("Name") or ref
            tags = item.get("Tags") or []
        else:
            continue
        if not ref:
            continue
        defaults = FEATURED_DEFAULTS.get(ref, {"image": f"{ref}:latest", "port": 8080})
        apps.append(
            {
                "id": ref,
                "name": name,
                "category": _categorize_app(ref, name, tags if isinstance(tags, list) else []),
                "image": defaults["image"],
                "port": defaults["port"],
                "icon": f"https://cdn.jsdelivr.net/gh/selfhst/icons/svg/{ref}.svg",
            }
        )
    CATALOG_PERSISTENT_CACHE.write_text(
        json.dumps({"hash": current_hash, "apps": apps}), encoding="utf-8"
    )
    return apps


CATALOG_CACHE = _load_catalog()
CATALOG_HASH = hashlib.sha256(CATALOG_FILE.read_bytes()).hexdigest() if CATALOG_FILE.exists() else ""
RUNTIME_CONFIG_FILE = Path("/tmp/verticelab-runtime-config.json")


class AdminConfigUpdate(BaseModel):
    domain: str
    git_repo_url: str
    dns_type: str = "adguard"
    dns_api_url: str = ""
    webhook_url: str = ""


@app.on_event("startup")
async def start_catalog_watcher():
    async def _watch():
        global CATALOG_CACHE, CATALOG_HASH
        while True:
            await asyncio.sleep(3600)
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    r = await client.get("https://raw.githubusercontent.com/selfhst/icons/main/index-consolidated.json")
                    if r.status_code == 200:
                        new_hash = hashlib.sha256(r.content).hexdigest()
                        if new_hash != CATALOG_HASH:
                            CATALOG_FILE.parent.mkdir(parents=True, exist_ok=True)
                            CATALOG_FILE.write_bytes(r.content)
                            CATALOG_HASH = new_hash
                            CATALOG_CACHE = _load_catalog()
            except Exception:
                pass

    asyncio.create_task(_watch())


class PublishRequest(BaseModel):
    app_id: str
    image: str
    port: int
    subdomain: Optional[str] = None
    auth_mode: str = "auth"
    rate_limit: bool = False
    with_postgres: bool = False
    env_vars: Optional[str] = None
    custom_compose: Optional[str] = None
    env_example: Optional[str] = None


class FileSaveRequest(BaseModel):
    path: str
    content: str


ACTIVITY_LOG: list[dict] = []


def _log_activity(action: str, detail: str):
    ACTIVITY_LOG.insert(0, {"time": time.strftime("%H:%M:%S"), "action": action, "detail": detail})
    del ACTIVITY_LOG[30:]


def _auth_repo_url() -> str:
    if not GIT_REPO_URL:
        raise HTTPException(status_code=400, detail="GIT_REPO_URL não configurada")
    if GITHUB_TOKEN and GIT_REPO_URL.startswith("https://"):
        return GIT_REPO_URL.replace("https://", f"https://x-access-token:{GITHUB_TOKEN}@", 1)
    return GIT_REPO_URL


def _run_git(args: list[str], cwd: Optional[Path] = None) -> str:
    res = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Erro Git: {res.stderr.strip()}")
    return res.stdout.strip()


@app.get("/api/health")
def health():
    return {"status": "ok", "version": "1.2.0", "domain": DOMAIN, "catalog_count": len(CATALOG_CACHE)}


@app.get("/api/admin/config")
def get_admin_config():
    return {
        "version": "2.2.0",
        "domain": DOMAIN,
        "git_repo_url": GIT_REPO_URL or "Não configurado",
        "git_branch": GIT_BRANCH,
        "github_token_configured": bool(GITHUB_TOKEN),
        "traefik_api_url": TRAEFIK_API_URL,
        "dns_type": os.getenv("DNS_TYPE", "adguard"),
        "dns_api_url": os.getenv("DNS_API_URL", ""),
        "webhook_url": os.getenv("WEBHOOK_URL", ""),
    }


@app.post("/api/admin/config")
def update_admin_config(cfg: AdminConfigUpdate):
    global DOMAIN, GIT_REPO_URL
    DOMAIN = cfg.domain.strip()
    GIT_REPO_URL = cfg.git_repo_url.strip()
    os.environ["DNS_TYPE"] = cfg.dns_type.strip()
    os.environ["DNS_API_URL"] = cfg.dns_api_url.strip()
    os.environ["WEBHOOK_URL"] = cfg.webhook_url.strip()
    RUNTIME_CONFIG_FILE.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
    return {"status": "saved", "message": "Configurações atualizadas com sucesso."}


@app.get("/api/system")
def get_system_metrics():
    load1, load5, load15 = os.getloadavg()
    cpu_count = os.cpu_count() or 1
    cpu_model = "CPU"
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        for line in cpuinfo.read_text(errors="replace").splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break

    mem_total_kb, mem_avail_kb = 0, 0
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        for line in meminfo.read_text().splitlines():
            if line.startswith("MemTotal:"):
                mem_total_kb = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                mem_avail_kb = int(line.split()[1])
    mem_used_gb = round((mem_total_kb - mem_avail_kb) / 1024 / 1024, 1)
    mem_total_gb = round(mem_total_kb / 1024 / 1024, 1)

    disks = []
    seen_devs = set()
    for path in ["/", "/srv/stacks", "/var"]:
        if Path(path).exists():
            d = shutil.disk_usage(path)
            key = (d.total, d.used)
            if key not in seen_devs:
                seen_devs.add(key)
                disks.append({
                    "mount": path,
                    "used_gb": round(d.used / (1024**3), 1),
                    "total_gb": round(d.total / (1024**3), 1),
                    "percent": round((d.used / d.total) * 100, 1) if d.total else 0,
                })

    temps = []
    for tz in sorted(Path("/sys/class/thermal").glob("thermal_zone*/temp")):
        try:
            val = int(tz.read_text().strip()) / 1000.0
            if 0 < val < 130:
                temps.append(round(val, 1))
        except Exception:
            pass

    return {
        "cpu_model": cpu_model,
        "cpu_cores": cpu_count,
        "load_1m": round(load1, 2),
        "cpu_percent_est": min(100, round((load1 / cpu_count) * 100, 1)),
        "temp_c": max(temps) if temps else None,
        "mem_used_gb": mem_used_gb,
        "mem_total_gb": mem_total_gb,
        "disk_used_gb": disks[0]["used_gb"] if disks else 0,
        "disk_total_gb": disks[0]["total_gb"] if disks else 0,
        "disks": disks,
    }


TODOS_FILE = Path("/tmp/verticelab-todos.json")


class TodoItem(BaseModel):
    text: str
    done: bool = False


@app.get("/api/todos")
def get_todos():
    if not TODOS_FILE.exists():
        default = [
            {"text": "Configurar Webhook GitHub → Komodo", "done": False},
            {"text": "Proteger rotas no Cloudflare Access", "done": False},
            {"text": "Agendar backup no Kopia", "done": False},
        ]
        TODOS_FILE.write_text(json.dumps(default), encoding="utf-8")
    return {"todos": json.loads(TODOS_FILE.read_text(encoding="utf-8"))}


@app.post("/api/todos")
def save_todos(items: list[TodoItem]):
    TODOS_FILE.write_text(json.dumps([i.model_dump() for i in items], indent=2), encoding="utf-8")
    return {"status": "ok"}


@app.get("/api/weather")
async def get_weather(city: str = Query("Sao Paulo")):
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.get(f"https://wttr.in/{city}?format=j1")
            r.raise_for_status()
            cur = r.json()["current_condition"][0]
            return {
                "city": city,
                "temp_c": cur["temp_C"],
                "desc": cur["weatherDesc"][0]["value"],
                "humidity": cur["humidity"],
            }
    except Exception as exc:
        return {"city": city, "error": str(exc)}


@app.get("/api/komodo/status")
async def get_komodo_status():
    komodo_url = os.getenv("KOMODO_API_URL", "http://verticelab-komodo-core:9120")
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.get(komodo_url)
            return {"installed": True, "url": komodo_url, "status": f"online (HTTP {r.status_code})"}
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Komodo não instalado ou inacessível em {komodo_url}: {exc}",
        )


@app.get("/api/network")
async def get_network_info():
    wan_ip = "Indisponível"
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.get("https://api.ipify.org")
            if r.status_code == 200:
                wan_ip = r.text.strip()
    except Exception:
        pass

    lan_ip = os.getenv("LAN_IP", "192.168.0.253")
    tailscale_ip = os.getenv("TAILSCALE_IP", "100.73.59.108")
    return {
        "wan_ip": wan_ip,
        "lan_ip": lan_ip,
        "tailscale_ip": tailscale_ip,
        "tailscale_status": "connected" if tailscale_ip else "disconnected",
    }


@app.get("/api/dns/status")
async def get_dns_status():
    dns_url = os.getenv("DNS_API_URL", "")
    dns_type = os.getenv("DNS_TYPE", "adguard")
    if not dns_url:
        return {"configured": False, "type": dns_type, "status": "Não configurado (defina DNS_API_URL)"}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            endpoint = f"{dns_url}/control/status" if dns_type == "adguard" else f"{dns_url}/admin/api.php?summary"
            r = await client.get(endpoint)
            return {"configured": True, "type": dns_type, "status": "online" if r.status_code < 400 else f"HTTP {r.status_code}"}
    except Exception as exc:
        return {"configured": True, "type": dns_type, "status": f"offline ({exc})"}


@app.get("/api/containers/{name}/logs")
def get_container_logs(name: str, tail: int = Query(100, ge=10, le=500)):
    try:
        client = docker.from_env()
        container = client.containers.get(name)
        logs = container.logs(tail=tail).decode("utf-8", errors="replace")
        return {"name": name, "logs": logs}
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/containers/{name}/inspect")
def inspect_container(name: str):
    try:
        client = docker.from_env()
        c = client.containers.get(name)
        mem_mb = 0.0
        cpu_pct = 0.0
        if c.status == "running":
            try:
                st = c.stats(stream=False)
                mem_mb = round(st.get("memory_stats", {}).get("usage", 0) / (1024 * 1024), 1)
                cpu_delta = st["cpu_stats"]["cpu_usage"]["total_usage"] - st["precpu_stats"]["cpu_usage"]["total_usage"]
                sys_delta = st["cpu_stats"]["system_cpu_usage"] - st["precpu_stats"]["system_cpu_usage"]
                if sys_delta > 0:
                    cpu_pct = round((cpu_delta / sys_delta) * len(st["cpu_stats"]["cpu_usage"].get("percpu_usage", [1])) * 100, 2)
            except Exception:
                pass
        return {
            "name": c.name,
            "status": c.status,
            "cpu_percent": cpu_pct,
            "memory_mb": mem_mb,
            "image": c.image.tags[0] if c.image.tags else str(c.image.id)[:12],
            "networks": list(c.attrs.get("NetworkSettings", {}).get("Networks", {}).keys()),
            "mounts": [m.get("Destination") for m in c.attrs.get("Mounts", [])],
            "labels": c.labels,
        }
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/files")
def list_files(path: str = Query("", description="Subcaminho dentro de /srv/stacks")):
    base = Path("/srv/stacks") if Path("/srv/stacks").exists() else Path("/app")
    target = (base / path.lstrip("/")).resolve()
    if not str(target).startswith(str(base.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="Caminho inválido")
    if target.is_file():
        return {"type": "file", "name": target.name, "content": target.read_text(errors="replace")[:20000]}
    entries = [
        {"name": p.name, "is_dir": p.is_dir(), "size": p.stat().st_size if p.is_file() else 0}
        for p in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    ]
    return {"type": "dir", "path": str(target.relative_to(base.resolve())), "entries": entries}


def _installed_container_names() -> set[str]:
    try:
        client = docker.from_env()
        return {c.name.lower() for c in client.containers.list(all=True)}
    except Exception:
        return set()


@app.get("/api/catalog")
def get_catalog(
    q: str = Query("", description="Filtro de busca"),
    category: str = Query("", description="Filtro de categoria"),
    page: int = Query(1, ge=1),
    per_page: int = Query(24, ge=1, le=100),
):
    query = q.strip().lower()
    cat_filter = category.strip()
    counts: dict[str, int] = {"": len(CATALOG_CACHE)}
    for a in CATALOG_CACHE:
        c = a["category"]
        counts[c] = counts.get(c, 0) + 1

    filtered = CATALOG_CACHE
    if cat_filter:
        filtered = [a for a in filtered if a["category"] == cat_filter]
    if query:
        filtered = [a for a in filtered if query in a["name"].lower() or query in a["id"].lower()]
    elif not cat_filter:
        featured_ids = set(FEATURED_DEFAULTS.keys())
        featured = [a for a in filtered if a["id"] in featured_ids]
        others = [a for a in filtered if a["id"] not in featured_ids]
        filtered = featured + others

    total = len(filtered)
    total_pages = max(1, (total + per_page - 1) // per_page)
    start = (page - 1) * per_page
    installed_names = _installed_container_names()
    page_items = []
    for a in filtered[start : start + per_page]:
        is_inst = any(a["id"] in cname for cname in installed_names)
        page_items.append({**a, "installed": is_inst})

    return {
        "apps": page_items,
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "counts": counts,
        "domain": DOMAIN,
    }


def _extract_container_url(c) -> str:
    for k, v in (c.labels or {}).items():
        if k.startswith("traefik.http.routers.") and k.endswith(".rule"):
            m = re.search(r"Host\(`([^`]+)`\)", str(v))
            if m:
                return f"https://{m.group(1)}"
    ports = c.attrs.get("NetworkSettings", {}).get("Ports", {}) or {}
    for _, bindings in ports.items():
        if bindings and isinstance(bindings, list):
            hp = bindings[0].get("HostPort")
            if hp:
                lan_ip = os.getenv("LAN_IP", "192.168.0.253")
                return f"http://{lan_ip}:{hp}"
    return ""


@app.get("/api/containers")
def get_containers():
    try:
        client = docker.from_env()
        containers = client.containers.list(all=True)
        return {
            "containers": [
                {
                    "name": c.name,
                    "image": c.image.tags[0] if c.image.tags else str(c.image.id)[:12],
                    "status": c.status,
                    "stack": c.labels.get("com.docker.compose.project", "avulso"),
                    "networks": list(c.attrs.get("NetworkSettings", {}).get("Networks", {}).keys()),
                    "url": _extract_container_url(c),
                }
                for c in containers
            ]
        }
    except Exception as exc:
        return {"containers": [], "error": str(exc)}


ROUTES_HEALTH_CACHE: dict[str, tuple[float, dict]] = {}


async def _check_route_health(url: str) -> dict:
    now = time.time()
    cached = ROUTES_HEALTH_CACHE.get(url)
    if cached and (now - cached[0]) < 60:
        return cached[1]
    try:
        async with httpx.AsyncClient(timeout=2.0, follow_redirects=True) as client:
            r = await client.get(url)
            ok = r.status_code < 400
            res = {"ok": ok, "code": r.status_code}
    except Exception:
        res = {"ok": False, "code": 0}
    ROUTES_HEALTH_CACHE[url] = (now, res)
    return res


@app.get("/api/routes")
async def get_traefik_routes():
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{TRAEFIK_API_URL}/api/http/routers")
            resp.raise_for_status()
            routers = [r for r in resp.json() if r.get("provider") == "docker"]

        routes = []
        tasks = []
        for r in routers:
            rule = r.get("rule", "")
            m = re.search(r"Host\(`([^`]+)`\)", rule)
            host = m.group(1) if m else ""
            url = f"https://{host}" if host else ""
            app_name = r.get("name", "").split("@")[0]
            routes.append({"name": app_name, "host": host, "url": url, "rule": rule})
            tasks.append(_check_route_health(url) if url else asyncio.sleep(0, result={"ok": False, "code": 0}))

        health_results = await asyncio.gather(*tasks)
        for route, h in zip(routes, health_results):
            route["ok"] = h["ok"]
            route["http_code"] = h["code"]
        return {"routes": routes}
    except Exception as exc:
        return {"routes": [], "error": str(exc)}


@app.post("/api/containers/{name}/action")
def container_action(name: str, action: str = Query(..., pattern="^(start|stop|restart)$")):
    try:
        client = docker.from_env()
        c = client.containers.get(name)
        getattr(c, action)()
        _log_activity("container", f"{action.upper()} em {name}")
        return {"status": "ok", "message": f"Container {name}: {action} executado."}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/files/save")
def save_file(req: FileSaveRequest):
    base = Path("/srv/stacks") if Path("/srv/stacks").exists() else Path("/app")
    target = (base / req.path.lstrip("/")).resolve()
    if not str(target).startswith(str(base.resolve())) or not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Arquivo inválido")
    try:
        target.write_text(req.content, encoding="utf-8")
        _log_activity("file", f"Editado {req.path}")
        return {"status": "ok", "message": f"Arquivo {target.name} salvo."}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/api/activity")
def get_activity():
    return {"activity": ACTIVITY_LOG}


@app.get("/api/history")
def get_deploy_history():
    if not REPO_DIR.exists():
        return {"history": []}
    try:
        out = _run_git(["log", "-n", "15", "--pretty=format:%h|%ad|%s", "--date=short"], cwd=REPO_DIR)
        items = []
        for line in out.splitlines():
            parts = line.split("|", 2)
            if len(parts) == 3:
                items.append({"hash": parts[0], "date": parts[1], "message": parts[2]})
        return {"history": items}
    except Exception:
        return {"history": []}


@app.post("/api/publish")
def publish_app(req: PublishRequest):
    sub = (req.subdomain or req.app_id).strip().lower()
    middlewares = []
    if req.auth_mode == "auth":
        middlewares.append("authelia@docker")
    if req.rate_limit:
        middlewares.append(f"{req.app_id}-ratelimit@docker")
    mw_label = f'\n      - "traefik.http.routers.{req.app_id}.middlewares={",".join(middlewares)}"' if middlewares else ""
    rl_labels = (
        f'\n      - "traefik.http.middlewares.{req.app_id}-ratelimit.ratelimit.average=100"'
        f'\n      - "traefik.http.middlewares.{req.app_id}-ratelimit.ratelimit.burst=50"'
        if req.rate_limit
        else ""
    )
    pg_service = (
        f"""
  {req.app_id}-db:
    image: postgres:16-alpine
    container_name: {req.app_id}-db
    restart: unless-stopped
    networks:
      - internal
    environment:
      POSTGRES_DB: {req.app_id}
      POSTGRES_USER: {req.app_id}
      POSTGRES_PASSWORD: changeme
    volumes:
      - /srv/stacks/{req.app_id}/db:/var/lib/postgresql/data
"""
        if req.with_postgres
        else ""
    )
    net_block = "networks:\n  proxy:\n    external: true\n  internal:\n    driver: bridge\n" if req.with_postgres else "networks:\n  proxy:\n    external: true\n"
    app_nets = "      - proxy\n      - internal" if req.with_postgres else "      - proxy"
    compose_content = req.custom_compose or f"""{net_block}
services:
  {req.app_id}:
    image: {req.image}
    container_name: {req.app_id}
    restart: unless-stopped
    networks:
{app_nets}
    volumes:
      - /srv/stacks/{req.app_id}/data:/data
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.{req.app_id}.rule=Host(`{sub}.{DOMAIN}`)"
      - "traefik.http.routers.{req.app_id}.entrypoints=web"
      - "traefik.http.services.{req.app_id}.loadbalancer.server.port={req.port}"{mw_label}{rl_labels}
{pg_service}"""

    repo_url = _auth_repo_url()
    if not REPO_DIR.exists():
        _run_git(["clone", "--branch", GIT_BRANCH, repo_url, str(REPO_DIR)])
    else:
        _run_git(["pull", "--rebase", "origin", GIT_BRANCH], cwd=REPO_DIR)

    _run_git(["config", "user.name", GIT_USER_NAME], cwd=REPO_DIR)
    _run_git(["config", "user.email", GIT_USER_EMAIL], cwd=REPO_DIR)

    stack_dir = REPO_DIR / "stacks" / req.app_id
    stack_dir.mkdir(parents=True, exist_ok=True)
    (stack_dir / "docker-compose.yml").write_text(compose_content, encoding="utf-8")
    env_content = req.env_vars or req.env_example
    if env_content:
        (stack_dir / ".env.example").write_text(env_content, encoding="utf-8")

    _run_git(["add", f"stacks/{req.app_id}/"], cwd=REPO_DIR)
    status = _run_git(["status", "--porcelain"], cwd=REPO_DIR)
    if not status:
        return {"status": "unchanged", "message": f"Stack {req.app_id} já está atualizada."}

    _run_git(["commit", "-m", f"feat(stack): publica {req.app_id} via VerticeLab"], cwd=REPO_DIR)
    _run_git(["push", "origin", GIT_BRANCH], cwd=REPO_DIR)

    webhook = os.getenv("WEBHOOK_URL", "").strip()
    if webhook:
        try:
            httpx.post(webhook, json={"content": f"🚀 VerticeLab: Stack `{req.app_id}` publicada em https://{sub}.{DOMAIN}"}, timeout=2.0)
        except Exception:
            pass

    return {
        "status": "published",
        "message": f"Stack {req.app_id} enviada para o Git! O Komodo fará o deploy em https://{sub}.{DOMAIN}",
    }


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
