import os
import subprocess
from pathlib import Path
from typing import Optional

import docker
from fastapi import FastAPI, HTTPException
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
REPO_DIR = Path("/tmp/verticelab-gitops")

CATALOG = [
    {
        "id": "jellyfin",
        "name": "Jellyfin",
        "description": "Servidor de mídia livre (filmes, séries e músicas)",
        "image": "lscr.io/linuxserver/jellyfin:latest",
        "port": 8096,
        "icon": "https://cdn.jsdelivr.net/gh/selfhst/icons/svg/jellyfin.svg",
        "category": "Mídia",
    },
    {
        "id": "nextcloud",
        "name": "Nextcloud",
        "description": "Nuvem pessoal para arquivos, calendário e sincronização",
        "image": "nextcloud:latest",
        "port": 80,
        "icon": "https://cdn.jsdelivr.net/gh/selfhst/icons/svg/nextcloud.svg",
        "category": "Produtividade",
    },
    {
        "id": "vaultwarden",
        "name": "Vaultwarden",
        "description": "Gerenciador de senhas compatível com Bitwarden",
        "image": "vaultwarden/server:latest",
        "port": 80,
        "icon": "https://cdn.jsdelivr.net/gh/selfhst/icons/svg/vaultwarden.svg",
        "category": "Segurança",
    },
    {
        "id": "paperless-ngx",
        "name": "Paperless-ngx",
        "description": "Gerenciador e digitalizador de documentos com OCR",
        "image": "ghcr.io/paperless-ngx/paperless-ngx:latest",
        "port": 8000,
        "icon": "https://cdn.jsdelivr.net/gh/selfhst/icons/svg/paperless-ngx.svg",
        "category": "Produtividade",
    },
    {
        "id": "uptime-kuma",
        "name": "Uptime Kuma",
        "description": "Monitoramento de disponibilidade e alertas",
        "image": "louislam/uptime-kuma:1",
        "port": 3001,
        "icon": "https://cdn.jsdelivr.net/gh/selfhst/icons/svg/uptime-kuma.svg",
        "category": "Monitoramento",
    },
    {
        "id": "it-tools",
        "name": "IT-Tools",
        "description": "Coleção de utilitários para desenvolvedores",
        "image": "corentinth/it-tools:latest",
        "port": 80,
        "icon": "https://cdn.jsdelivr.net/gh/selfhst/icons/svg/it-tools.svg",
        "category": "Utilitários",
    },
]


class PublishRequest(BaseModel):
    app_id: str
    image: str
    port: int
    subdomain: Optional[str] = None
    custom_compose: Optional[str] = None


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
    return {"status": "ok", "domain": DOMAIN}


@app.get("/api/catalog")
def get_catalog():
    return {"apps": CATALOG, "domain": DOMAIN}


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


@app.post("/api/publish")
def publish_app(req: PublishRequest):
    sub = (req.subdomain or req.app_id).strip().lower()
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
      - "traefik.http.services.{req.app_id}.loadbalancer.server.port={req.port}"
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

    _run_git(["add", f"stacks/{req.app_id}/docker-compose.yml"], cwd=REPO_DIR)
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
