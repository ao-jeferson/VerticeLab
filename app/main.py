import json
import os
import shutil
import subprocess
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


def _load_catalog() -> list[dict]:
    if not CATALOG_FILE.exists():
        return []
    raw = json.loads(CATALOG_FILE.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("icons", raw.get("apps", []))
    apps = []
    for item in items:
        if isinstance(item, str):
            ref = item
            name = item.replace("-", " ").title()
            tags = ["Self-Hosted"]
        elif isinstance(item, list) and item:
            ref = str(item[0]).lower().replace(" ", "-")
            name = str(item[0])
            tags = ["Self-Hosted"]
        elif isinstance(item, dict):
            ref = item.get("Reference") or item.get("id") or item.get("Name", "").lower().replace(" ", "-")
            name = item.get("Name") or ref
            tags = item.get("Tags") or ["Self-Hosted"]
        else:
            continue
        if not ref:
            continue
        defaults = FEATURED_DEFAULTS.get(ref, {"image": f"{ref}:latest", "port": 8080})
        apps.append(
            {
                "id": ref,
                "name": name,
                "category": tags[0] if isinstance(tags, list) and tags else "Self-Hosted",
                "image": defaults["image"],
                "port": defaults["port"],
                "icon": f"https://cdn.jsdelivr.net/gh/selfhst/icons/svg/{ref}.svg",
            }
        )
    return apps


CATALOG_CACHE = _load_catalog()


class PublishRequest(BaseModel):
    app_id: str
    image: str
    port: int
    subdomain: Optional[str] = None
    auth_mode: str = "auth"
    env_vars: Optional[str] = None
    custom_compose: Optional[str] = None
    env_example: Optional[str] = None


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
        "version": "1.2.0",
        "domain": DOMAIN,
        "git_repo_url": GIT_REPO_URL or "Não configurado",
        "git_branch": GIT_BRANCH,
        "github_token_configured": bool(GITHUB_TOKEN),
        "traefik_api_url": TRAEFIK_API_URL,
    }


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

    return {
        "cpu_model": cpu_model,
        "cpu_cores": cpu_count,
        "load_1m": round(load1, 2),
        "cpu_percent_est": min(100, round((load1 / cpu_count) * 100, 1)),
        "mem_used_gb": mem_used_gb,
        "mem_total_gb": mem_total_gb,
        "disk_used_gb": disks[0]["used_gb"] if disks else 0,
        "disk_total_gb": disks[0]["total_gb"] if disks else 0,
        "disks": disks,
    }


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


@app.get("/api/catalog")
def get_catalog(q: str = Query("", description="Filtro de busca"), limit: int = Query(36, ge=1, le=200)):
    query = q.strip().lower()
    if query:
        filtered = [a for a in CATALOG_CACHE if query in a["name"].lower() or query in a["id"].lower() or query in a["category"].lower()]
    else:
        featured_ids = set(FEATURED_DEFAULTS.keys())
        featured = [a for a in CATALOG_CACHE if a["id"] in featured_ids]
        others = [a for a in CATALOG_CACHE if a["id"] not in featured_ids]
        filtered = featured + others
    return {"apps": filtered[:limit], "total": len(filtered), "domain": DOMAIN}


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
                }
                for c in containers
            ]
        }
    except Exception as exc:
        return {"containers": [], "error": str(exc)}


@app.get("/api/routes")
async def get_traefik_routes():
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{TRAEFIK_API_URL}/api/http/routers")
            resp.raise_for_status()
            routers = resp.json()
            return {
                "routes": [
                    {"name": r.get("name"), "rule": r.get("rule"), "status": r.get("status")}
                    for r in routers
                    if r.get("provider") == "docker"
                ]
            }
    except Exception as exc:
        return {"routes": [], "error": str(exc)}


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
    auth_label = (
        '\n      - "traefik.http.routers.' + req.app_id + '.middlewares=authelia@docker"'
        if req.auth_mode == "auth"
        else ""
    )
    compose_content = req.custom_compose or f"""networks:
  proxy:
    external: true

services:
  {req.app_id}:
    image: {req.image}
    container_name: {req.app_id}
    restart: unless-stopped
    networks:
      - proxy
    volumes:
      - /srv/stacks/{req.app_id}/data:/data
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.{req.app_id}.rule=Host(`{sub}.{DOMAIN}`)"
      - "traefik.http.routers.{req.app_id}.entrypoints=web"
      - "traefik.http.services.{req.app_id}.loadbalancer.server.port={req.port}"{auth_label}
"""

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

    return {
        "status": "published",
        "message": f"Stack {req.app_id} enviada para o Git! O Komodo fará o deploy em https://{sub}.{DOMAIN}",
    }


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")
