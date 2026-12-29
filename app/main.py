import asyncio
import contextlib
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import tarfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import urlparse

import docker
import httpx
import yaml
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import access
import admin_sync
import alerts
import app_address
import app_backup
import app_data
import app_login
import app_options
import app_problems
import app_protection
import app_route
import compose_check
import compose_images
import app_control
import app_diagnosis
import app_icons
import catalog
import cloudflare_api
import app_removal
import app_update
import backup_api
import config_history
import credentials
from deploys import DeployTracker
import disk_usage
import history
import home_layout
import feeds
import home_widgets
import minecraft
import github_release
import trello
import uptime_kuma
import calendar_ics
import rates
import importer
import host_admin
import host_disks
import host_files
import files_api
import host_union
import host_helper
import host_info
import host_certs
import host_checks as host_checks_mod
import host_logs
import host_orphans
import host_net
import network_diagram
import image_ref
import infra_apply
import panel_update
import release_notes
import komodo_setup
import metrics
import notify
import ai_connections
import ai_providers
import weekly_summary
from datetime import datetime
import update_api
import wallpapers
import weather
import auth as authn
from version import COMMIT, VERSION
import registry
import setup_store as setupdb
import shortcuts
import terminal
import version_notes
from suggestions import pick_suggestions

app = FastAPI(title="VerticeLab")

DOMAIN = os.getenv("DOMAIN", "seudominio.com")
GIT_REPO_URL = os.getenv("GIT_REPO_URL", "")
# Pasta do repositório GitOps com um diretório por app (antes "stacks/").
APPS_DIR = "App"
GIT_BRANCH = os.getenv("GIT_BRANCH", "main")
GIT_USER_NAME = os.getenv("GIT_USER_NAME", "VerticeLab")
GIT_USER_EMAIL = os.getenv("GIT_USER_EMAIL", "verticelab@localhost")
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
# Porta interna do Traefik, que só existe na rede proxy e só responde a lista de rotas.
TRAEFIK_API_URL = os.getenv("TRAEFIK_API_URL") or "http://verticelab-traefik:8080"
REPO_DIR = Path("/tmp/verticelab-gitops")
# Muda a cada início do processo: o assistente usa para saber que o painel já reiniciou.
BOOT_ID = uuid.uuid4().hex


def _load_platform_config() -> None:
    """Lê do infra/.env o que o assistente grava. O arquivo vale mais que o ambiente do container."""
    global DOMAIN, GIT_REPO_URL, GIT_BRANCH, GIT_USER_EMAIL, GITHUB_TOKEN
    DOMAIN = admin_sync.read_setting("DOMAIN")
    GIT_REPO_URL = admin_sync.read_setting("GIT_REPO_URL")
    GIT_BRANCH = admin_sync.read_setting("GIT_BRANCH") or "main"
    GIT_USER_EMAIL = admin_sync.read_setting("GIT_USER_EMAIL") or "verticelab@localhost"
    GITHUB_TOKEN = admin_sync.read_setting("GITHUB_TOKEN")


_load_platform_config()
# Aparecem primeiro na Loja.
FEATURED_IDS = {"jellyfin", "nextcloud", "vaultwarden", "paperless-ngx", "uptime-kuma", "it-tools", "homepage", "n8n"}
# Apps sem pastas conhecidas: palpite, que a pessoa pode corrigir na instalação.
DEFAULT_VOLUMES = ["/data"]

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


CATALOG, ICON_IDS = catalog.load()


def _all_app_details() -> dict:
    """Só os apps conferidos à mão: imagem, porta e pastas certas."""
    return {ref: a for ref, a in CATALOG.items() if a["origin"] == "curado"}


def _app_details(ref: str) -> dict:
    app = CATALOG.get(ref, {})
    return app if app.get("origin") == "curado" else {}


def _known_app(ref: str) -> dict:
    return CATALOG.get(ref, {})


def _store_apps() -> list[dict]:
    return [
        {
            "id": ref,
            "name": a["name"],
            "category": _categorize_app(ref, a["name"], []),
            "image": a.get("image", ""),
            "port": a.get("port") or 8080,
            "icon": a["icon"],
            "description": a["description"],
            "volumes": a.get("volumes", DEFAULT_VOLUMES),
            "suggest": a["suggest"],
            "defaults": a["defaults"],
        }
        for ref, a in CATALOG.items()
    ]


CATALOG_CACHE = _store_apps()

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
        global CATALOG, ICON_IDS, CATALOG_CACHE
        etag = problem = ""
        while True:
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    content, etag = await catalog.fetch(client, etag)
                if content:
                    CATALOG, ICON_IDS = catalog.accept(content, CATALOG)
                    CATALOG_CACHE = _store_apps()
                problem = ""
            except Exception as exc:
                # Continua com a última cópia boa. O aviso sai uma vez por problema.
                if str(exc) != problem:
                    problem = str(exc)
                    print(f"[catálogo] não foi possível atualizar: {problem}", flush=True)
            await asyncio.sleep(3600)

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
    volumes: Optional[list[str]] = None  # pastas de dados no container; None usa as do catálogo
    server: str = ""  # servidor do Komodo onde o app roda (nome ou id); vazio é este host
    accept_data_loss: bool = False
    options: Optional[app_options.Options] = None  # None: chamada antiga, sem as opções de instalação
    accept_image: bool = False  # imagem que o registro não mostrou, como uma privada
    login_password: Optional[str] = None  # senha do VerticeLab, só com login_mode "panel"; não é gravada nem registrada
    accept_risks: bool = False  # acesso amplo ao servidor (app_options.risks)
    install_volume: str = ""  # volume do servidor onde o app fica; vazio é /srv/stacks
    data_volume: Optional[str] = None  # volume dos dados; None segue o de instalação


HISTORY = history.History(history.DB_FILE)
HOST_ACTIVITY = "servidor"  # só administradores veem, como o registro em Administração
# Também escondidos de usuário comum: trazem nomes de contas, IPs e o que foi digitado no login.
ADMIN_ACTIVITY = (HOST_ACTIVITY, "auth", "autenticação", "usuários", "setup", "configuração", "terminal", "notificações")


def _log_activity(action: str, detail: str):
    try:
        HISTORY.add_activity(action, detail)
    except sqlite3.Error as exc:
        # Disco cheio, por exemplo: a ação já aconteceu e não pode falhar por causa do registro.
        print(f"[historico] não gravou {action}: {exc}", flush=True)


def _log_host_action(entry: dict) -> None:
    if entry["status"] != "pedido":
        _log_activity(HOST_ACTIVITY, f"{entry['action']}: {entry['status']} ({entry['actor']})")


host_admin.on_record = _log_host_action


@app.on_event("startup")
async def start_history_cleanup():
    async def _watch():
        while True:
            try:
                await asyncio.to_thread(HISTORY.prune)
            except sqlite3.Error as exc:
                print(f"[historico] limpeza falhou: {exc}", flush=True)
            await asyncio.sleep(6 * 3600)
    asyncio.create_task(_watch())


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
        # A URL do remoto leva o token: nunca vai para a tela.
        raise HTTPException(status_code=500, detail=f"Erro Git: {re.sub(r'//[^@/\s]+@', '//', res.stderr.strip())}")
    return res.stdout.strip()


@app.get("/api/health")
def health():
    return {"status": "ok", "version": VERSION, "commit": COMMIT, "domain": DOMAIN, "catalog_count": len(CATALOG_CACHE)}


@app.get("/api/admin/config")
def get_admin_config():
    return {
        "version": VERSION,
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
    repo = cfg.git_repo_url.strip()
    if repo == "Não configurado":
        repo = ""  # Texto que a leitura devolve quando não há repositório.
    if repo and repo != GIT_REPO_URL:
        if not infra_apply.REPO_URL_RE.match(repo):
            raise HTTPException(status_code=400, detail="Informe a URL HTTPS do repositório.")
        if GITHUB_TOKEN and not infra_apply.same_host(repo, GIT_REPO_URL):
            raise HTTPException(status_code=400, detail="O token salvo é de outro servidor. Troque o repositório pelo assistente, com um token novo.")
    DOMAIN = cfg.domain.strip()
    GIT_REPO_URL = repo
    os.environ["DNS_TYPE"] = cfg.dns_type.strip()
    os.environ["DNS_API_URL"] = cfg.dns_api_url.strip()
    os.environ["WEBHOOK_URL"] = cfg.webhook_url.strip()
    RUNTIME_CONFIG_FILE.write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
    return {"status": "saved", "message": "Configurações atualizadas com sucesso."}


# ---------- cache TTL (evita refazer chamadas externas e leituras caras a cada requisição) ----------
_TTL_CACHE: dict[str, tuple[float, object]] = {}


def _ttl_get(key: str, ttl: float):
    item = _TTL_CACHE.get(key)
    if item and (time.time() - item[0]) < ttl:
        return item[1]
    return None


def _is_error_payload(value) -> bool:
    return isinstance(value, dict) and bool(value.get("error"))


async def _cached_async(key: str, ttl: float, producer):
    hit = _ttl_get(key, ttl)
    if hit is not None:
        return hit
    value = await producer()
    if not _is_error_payload(value):
        _TTL_CACHE[key] = (time.time(), value)
    return value


def _cached_sync(key: str, ttl: float, producer):
    hit = _ttl_get(key, ttl)
    if hit is not None:
        return hit
    value = producer()
    if not _is_error_payload(value):
        _TTL_CACHE[key] = (time.time(), value)
    return value


def _invalidate(*keys: str) -> None:
    for key in keys:
        _TTL_CACHE.pop(key, None)


def _deploy_done(update_id: str) -> bool:
    try:
        update = _komodo_call_sync("read", "GetUpdate", {"id": update_id})
    except HTTPException:
        return False  # Sem resposta do Komodo, não dá para afirmar que terminou.
    if not isinstance(update, dict) or update.get("status") != "Complete":
        return False
    _invalidate("containers")  # A lista em cache ainda mostra a versão antiga.
    return True


DEPLOYS = DeployTracker(_deploy_done)


# ---------- métricas do host: amostragem em segundo plano ----------
# Dentro do container, /proc é o do container. Com /proc do host montado em HOST_PROC,
# lemos o namespace de rede do PID 1 do host (interfaces reais: eth0, wlan0, tailscale0...).
HOST_PROC = Path(os.getenv("HOST_PROC", "/proc"))
NET_IGNORED_PREFIXES = ("lo", "docker", "veth", "br-", "virbr")
NET_HISTORY_MAX = 60
METRICS: dict = {
    "cpu_percent": 0.0,
    "cpu_temp_c": None,
    "cpu_temps": [],
    "net": [],
    "net_history": [],
    "sampled_at": None,
}


def _read_net_counters() -> dict[str, tuple[int, int]]:
    path = HOST_PROC / "1" / "net" / "dev"
    if not path.exists():
        path = HOST_PROC / "net" / "dev"
    counters: dict[str, tuple[int, int]] = {}
    for line in path.read_text().splitlines()[2:]:
        if ":" not in line:
            continue
        name, data = line.split(":", 1)
        name = name.strip()
        if name.startswith(NET_IGNORED_PREFIXES):
            continue
        fields = data.split()
        counters[name] = (int(fields[0]), int(fields[8]))
    return counters


def _read_cpu_times() -> tuple[int, int]:
    """(ociosos, total) em jiffies, a partir da linha agregada de /proc/stat."""
    values = [int(v) for v in (HOST_PROC / "stat").read_text().splitlines()[0].split()[1:9]]
    idle = values[3] + values[4]
    return idle, sum(values)


def _read_memory() -> tuple[int, int]:
    """(em uso, total) em KB."""
    total = available = 0
    meminfo = HOST_PROC / "meminfo"
    if meminfo.exists():
        for line in meminfo.read_text().splitlines():
            if line.startswith("MemTotal:"):
                total = int(line.split()[1])
            elif line.startswith("MemAvailable:"):
                available = int(line.split()[1])
    return total - available, total


# Discos físicos: partições e discos virtuais de loop ficam de fora para não contar a mesma leitura duas vezes.
PHYSICAL_DISK = re.compile(r"^(sd[a-z]+|vd[a-z]+|hd[a-z]+|xvd[a-z]+|nvme\d+n\d+|mmcblk\d+)$")
DISK_SECTOR = 512


def _read_swap() -> float | None:
    """Porcentagem da swap em uso, ou None quando o servidor não tem swap."""
    total = free = 0
    meminfo = HOST_PROC / "meminfo"
    if meminfo.exists():
        for line in meminfo.read_text().splitlines():
            if line.startswith("SwapTotal:"):
                total = int(line.split()[1])
            elif line.startswith("SwapFree:"):
                free = int(line.split()[1])
    return round(100 * (total - free) / total, 1) if total else None


def _read_disk_bytes() -> int:
    """Bytes lidos e escritos desde o boot, nos discos físicos (/proc/diskstats)."""
    total = 0
    stats = HOST_PROC / "diskstats"
    if stats.exists():
        for line in stats.read_text().splitlines():
            fields = line.split()
            if len(fields) >= 10 and PHYSICAL_DISK.match(fields[2]):
                total += (int(fields[5]) + int(fields[9])) * DISK_SECTOR
    return total


DISK_LAST: dict = {}  # última leitura, para calcular a taxa entre duas amostras


RECORDER = metrics.Recorder(HISTORY)


def _record_host(seconds: float, now: float, ifaces: list[dict]) -> None:
    used, total = _read_memory()
    counted = metrics.physical(i["name"] for i in ifaces)
    disk = _read_disk_bytes()
    io = None
    # A taxa só vale entre duas leituras seguidas: depois de uma pausa, ou se o contador voltou, fica vazia.
    if DISK_LAST and 0 < now - DISK_LAST["t"] < 60 and disk >= DISK_LAST["bytes"]:
        io = round((disk - DISK_LAST["bytes"]) / (now - DISK_LAST["t"]))
    DISK_LAST.update(bytes=disk, t=now)
    RECORDER.add(metrics.HOST, {
        "cpu": METRICS["cpu_percent"],
        "memory": 100 * used / total if total else None,
        "swap": _read_swap(),
        "io": io,
        "temp": METRICS["cpu_temp_c"],
        "rx": sum(i["rx_bps"] for i in ifaces if i["name"] in counted),
        "tx": sum(i["tx_bps"] for i in ifaces if i["name"] in counted),
    }, seconds, now)


@app.on_event("startup")
async def start_metrics_flush():
    async def _watch():
        while True:
            await asyncio.sleep(metrics.FLUSH_EVERY)
            await asyncio.to_thread(RECORDER.flush)
    asyncio.create_task(_watch())


@app.on_event("startup")
async def start_app_sampler():
    sampler = metrics.AppSampler(RECORDER)

    def _sample() -> None:
        client = docker.from_env()
        try:
            sampler.sample(client, time.time())
        finally:
            client.close()

    async def _watch():
        failure = ""
        while True:
            try:
                await asyncio.to_thread(_sample)
                failure = ""
            except Exception as exc:
                if str(exc) != failure:
                    failure = str(exc)
                    print(f"[metricas] uso dos apps não lido: {type(exc).__name__}: {exc}", flush=True)
            await asyncio.sleep(metrics.APP_SAMPLE_EVERY)
    asyncio.create_task(_watch())


@app.on_event("shutdown")
def flush_metrics_on_exit():
    RECORDER.flush()


async def _metrics_loop() -> None:
    prev_net: Optional[dict] = None
    prev_cpu: Optional[tuple[int, int]] = None
    prev_time: Optional[float] = None
    while True:
        now = time.time()
        try:
            counters = _read_net_counters()
            cpu = _read_cpu_times()
            sensors = host_info.cpu_sensors()
            METRICS["cpu_temp_c"] = host_info.cpu_temperature(sensors)
            METRICS["cpu_temps"] = [{"label": s["label"], "temp_c": s["temp_c"]} for s in sensors]
            if prev_net is not None and prev_time is not None:
                dt = max(now - prev_time, 0.001)
                ifaces = []
                total_rx = total_tx = 0.0
                for name, (rx, tx) in counters.items():
                    rx_rate = tx_rate = 0.0
                    if name in prev_net:
                        prx, ptx = prev_net[name]
                        rx_rate = max(rx - prx, 0) / dt
                        tx_rate = max(tx - ptx, 0) / dt
                    ifaces.append({
                        "name": name,
                        "rx_bps": round(rx_rate),
                        "tx_bps": round(tx_rate),
                        "rx_total_gb": round(rx / 1e9, 2),
                        "tx_total_gb": round(tx / 1e9, 2),
                    })
                    total_rx += rx_rate
                    total_tx += tx_rate
                METRICS["net"] = ifaces
                history = METRICS["net_history"]
                history.append({"t": round(now), "rx": round(total_rx), "tx": round(total_tx)})
                del history[:-NET_HISTORY_MAX]
                if prev_cpu is not None:
                    idle_d = cpu[0] - prev_cpu[0]
                    total_d = cpu[1] - prev_cpu[1]
                    if total_d > 0:
                        METRICS["cpu_percent"] = round(100.0 * (1 - idle_d / total_d), 1)
                # Relógio acertado ou servidor suspenso: o intervalo não diz nada sobre o uso.
                if now - prev_time < 60:
                    _record_host(dt, now, ifaces)
            prev_net, prev_cpu, prev_time = counters, cpu, now
            METRICS["sampled_at"] = round(now)
        except Exception:
            pass
        await asyncio.sleep(2)


@app.on_event("startup")
async def start_weekly_summary():
    """Resumo semanal pelos canais de aviso. A verificação é a cada 15 min; o envio sai uma vez por semana."""
    async def _watch():
        while True:
            await asyncio.sleep(15 * 60)
            try:
                now = datetime.now().astimezone()
                if weekly_summary.due(now, weekly_summary.last_sent()):
                    series = (await asyncio.to_thread(RECORDER.series, metrics.HOST, "7d"))["series"]
                    alerts = await asyncio.to_thread(HISTORY.alerts, 0)
                    uptime = float((HOST_PROC / "uptime").read_text().split()[0])
                    text = weekly_summary.build(series, alerts, uptime, now)
                    await asyncio.to_thread(notify.dispatch_all, text)
                    weekly_summary.mark_sent(now)
            except Exception as exc:
                print(f"[resumo] não enviado: {type(exc).__name__}: {exc}", flush=True)
    asyncio.create_task(_watch())


@app.on_event("startup")
async def start_metrics_sampler():
    asyncio.create_task(_metrics_loop())


@app.on_event("startup")
def clean_host_helpers():
    try:
        host_helper.remove_leftovers()
    except Exception as exc:
        print(f"[host] limpeza dos auxiliares falhou: {type(exc).__name__}", flush=True)


@app.get("/api/system")
def get_system_metrics():
    load1, load5, load15 = os.getloadavg()
    cpu_count = os.cpu_count() or 1
    cpu_model = "CPU"
    cpuinfo = HOST_PROC / "cpuinfo"
    if cpuinfo.exists():
        for line in cpuinfo.read_text(errors="replace").splitlines():
            if line.startswith("model name"):
                cpu_model = line.split(":", 1)[1].strip()
                break

    mem_used_kb, mem_total_kb = _read_memory()
    mem_used_gb = round(mem_used_kb / 1024 / 1024, 1)
    mem_total_gb = round(mem_total_kb / 1024 / 1024, 1)

    storage = host_disks.storage()
    disks = storage["disks"]

    uptime_seconds = 0
    uptime_file = HOST_PROC / "uptime"
    if uptime_file.exists():
        uptime_seconds = int(float(uptime_file.read_text().split()[0]))

    return {
        "hostname": host_info.hostname(),
        "uptime_seconds": uptime_seconds,
        "cpu_model": cpu_model,
        "cpu_cores": cpu_count,
        "load_1m": round(load1, 2),
        "cpu_percent_est": METRICS["cpu_percent"],
        "temp_c": METRICS["cpu_temp_c"],
        "cpu_temps": METRICS["cpu_temps"],
        "sampled_at": METRICS["sampled_at"],
        "mem_used_gb": mem_used_gb,
        "mem_total_gb": mem_total_gb,
        "disk_used_gb": (disks[0]["used_gb"] if disks else 0) or 0,
        "disk_total_gb": (disks[0]["total_gb"] if disks else 0) or 0,
        "disks": disks,
        "disks_loading": storage["loading"],
        "disks_error": storage["error"],
    }


@app.get("/api/metrics")
def get_metrics(period: Literal["24h", "7d"] = "24h"):
    return RECORDER.series(metrics.HOST, period)


@app.get("/api/metrics/apps")
def get_apps_metrics(period: Literal["24h", "7d"] = "24h"):
    return {"apps": [{"app": name, **values} for name, values in RECORDER.apps(period).items()]}


@app.get("/api/metrics/apps/{name}")
def get_app_metrics(name: str, period: Literal["24h", "7d"] = "24h"):
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    return RECORDER.series(name, period)


@app.get("/api/system/sensors")
def get_system_sensors():
    sensors = host_info.all_sensors()
    return {"sensors": sensors + host_disks.smart_sensors(sensors)}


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


async def _fetch_weather(city: str) -> dict:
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


@app.get("/api/weather")
async def get_weather(city: str = Query("Sao Paulo")):
    # Clima muda devagar: 10 min por cidade.
    return await _cached_async(f"weather:{city}", 600, lambda: _fetch_weather(city))


# ---------- Komodo: cliente da API (X-API-KEY / X-API-SECRET) ----------
# Paths documentados: POST {url}/read/<Tipo> e POST {url}/execute/<Tipo>, corpo = parâmetros.
# Tipos usados: GetVersion, ListStacks (read) e DeployStack (execute).
KOMODO_API_URL = os.getenv("KOMODO_API_URL", "http://verticelab-komodo-core:9120").rstrip("/")
KOMODO_API_KEY = os.getenv("KOMODO_API_KEY", "")
KOMODO_API_SECRET = os.getenv("KOMODO_API_SECRET", "")
KOMODO_SYNC_NAME = os.getenv("KOMODO_SYNC_NAME", "").strip()


def _komodo_headers() -> Optional[dict]:
    """API key do infra/.env, que o painel cria ou troca sem reiniciar; sem ela, a do ambiente."""
    key, secret = admin_sync.stored_komodo_credentials()
    if not (key and secret):
        key, secret = KOMODO_API_KEY, KOMODO_API_SECRET
    if not (key and secret):
        return None
    return {"X-API-KEY": key, "X-API-SECRET": secret}


def _komodo_configured() -> bool:
    return _komodo_headers() is not None


async def _komodo_call(kind: str, type_name: str, params: Optional[dict] = None):
    if kind not in ("read", "execute"):
        raise ValueError("kind inválido")
    if not _komodo_configured():
        raise HTTPException(status_code=503, detail="Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env")
    headers = _komodo_headers()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(f"{KOMODO_API_URL}/{kind}/{type_name}", headers=headers, json=params or {})
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Komodo inacessível em {KOMODO_API_URL}: {exc}")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Komodo {type_name} falhou: HTTP {r.status_code} {r.text[:200]}")
    try:
        return r.json()
    except Exception:
        return r.text


def _komodo_call_sync(kind: str, type_name: str, params: Optional[dict] = None):
    """Mesma chamada de _komodo_call, para endpoints síncronos (publish usa git via subprocess)."""
    if kind not in ("read", "execute"):
        raise ValueError("kind inválido")
    if not _komodo_configured():
        raise HTTPException(status_code=503, detail="Komodo sem credenciais (KOMODO_API_KEY / KOMODO_API_SECRET)")
    headers = _komodo_headers()
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{KOMODO_API_URL}/{kind}/{type_name}", headers=headers, json=params or {})
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Komodo inacessível em {KOMODO_API_URL}: {exc}")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"{type_name}: HTTP {r.status_code} {r.text[:200]}")
    try:
        return r.json()
    except Exception:
        return r.text


def _komodo_sync_and_deploy(app_id: str, secrets: Optional[dict[str, str]] = None, server: str = "") -> tuple[list[str], str]:
    """Após o push: RunSync, se KOMODO_SYNC_NAME estiver definido; senão, registra o app como Stack.
    Por fim, pede o deploy. Devolve os avisos e o id do deploy, que roda em segundo plano no Komodo.
    `server` escolhe o servidor do Komodo ao criar o Stack; com Resource Sync, quem escolhe é o sync."""
    warnings: list[str] = []
    if KOMODO_SYNC_NAME:
        if server:
            warnings.append("Este painel usa um Resource Sync do Komodo: o servidor do app vem do sync, não da escolha aqui.")
        try:
            _komodo_call_sync("execute", "RunSync", {"sync": KOMODO_SYNC_NAME})
        except HTTPException as e:
            warnings.append(f"RunSync: {e.detail}")
    else:
        app_dir = REPO_DIR / APPS_DIR / app_id
        env_file = app_dir / ".env.example"
        try:
            komodo_setup.ensure_stack(
                app_id,
                (app_dir / "docker-compose.yml").read_text(encoding="utf-8"),
                env_file.read_text(encoding="utf-8") if env_file.exists() else "",
                secrets,
                server,
            )
        except (admin_sync.KomodoError, httpx.HTTPError, OSError, RuntimeError) as exc:
            return [str(exc) or type(exc).__name__], ""
    update_id = ""
    try:
        update = _komodo_call_sync("execute", "DeployStack", {"stack": app_id})
        update_id = ((update.get("_id") or {}).get("$oid") or "") if isinstance(update, dict) else ""
        if update_id:
            DEPLOYS.requested(app_id, update_id)
    except HTTPException as e:
        warnings.append(f"DeployStack: {e.detail}")
    _invalidate("komodo_stacks")
    return warnings, update_id


# Deploy interrompido pela limpeza de imagens do Komodo -> id da segunda e última tentativa.
DEPLOY_RETRIES: dict[str, str] = {}


@app.get("/api/deploys/{update_id}")
async def deploy_status(update_id: str):
    """Andamento de um deploy pedido ao Komodo: running, ok ou failed, com o motivo da falha."""
    if not re.fullmatch(r"[0-9a-f]{24}", update_id):
        raise HTTPException(status_code=400, detail="Deploy inválido.")
    update = await _komodo_call("read", "GetUpdate", {"id": DEPLOY_RETRIES.get(update_id, update_id)})
    if update.get("status") != "Complete":
        return {"state": "running", "error": ""}
    if update_id not in DEPLOY_RETRIES and komodo_setup.interrupted_by_prune(update):
        # Marca antes de pedir: outra aba consultando o mesmo deploy não pede de novo.
        DEPLOY_RETRIES[update_id] = update_id
        again = await _komodo_call("execute", "DeployStack", {"stack": update["target"]["id"]})
        new_id = (again.get("_id") or {}).get("$oid")
        if new_id:
            DEPLOY_RETRIES[update_id] = new_id
            return {"state": "running", "error": ""}
    _invalidate("containers")
    if update.get("success"):
        return {"state": "ok", "error": ""}
    return {"state": "failed", "error": komodo_setup.failure_reason(update)}


@app.get("/api/komodo/status")
async def get_komodo_status():
    if not _komodo_configured():
        raise HTTPException(status_code=503, detail="Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env")
    version = await _komodo_call("read", "GetVersion")
    return {"installed": True, "url": KOMODO_API_URL, "status": "online", "version": version}


async def _fetch_komodo_stacks() -> dict:
    version = await _komodo_call("read", "GetVersion")
    raw = await _komodo_call("read", "ListStacks", {})
    items = raw if isinstance(raw, list) else (raw.get("stacks", []) if isinstance(raw, dict) else [])
    stacks = []
    for item in items:
        if not isinstance(item, dict):
            continue
        info = item.get("info") or {}
        stacks.append({
            "name": item.get("name") or item.get("id") or "?",
            "server": info.get("server_id") or item.get("server") or "",
            "state": info.get("state") or item.get("state") or "",
        })
    return {"version": version, "stacks": stacks}


@app.get("/api/komodo/stacks")
async def get_komodo_stacks():
    # Lista de stacks do Komodo: 30 s. Erros não entram no cache.
    # Leitura degrada com estado honesto: sem credenciais ou com o Komodo
    # inacessível, responde available=False em vez de 503, para a tela Casa
    # não quebrar nem poluir o console. Deploy e status seguem estritos.
    if not _komodo_configured():
        return {"available": False, "stacks": [],
                "message": "Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env"}
    try:
        data = await _cached_async("komodo_stacks", 30, _fetch_komodo_stacks)
    except HTTPException as exc:
        if exc.status_code in (502, 503):
            return {"available": False, "stacks": [], "message": str(exc.detail)}
        raise
    return {"available": True, **data}


@app.post("/api/komodo/stacks/{name}/deploy")
async def deploy_komodo_stack(name: str):
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido")
    result = await _komodo_call("execute", "DeployStack", {"stack": name})
    _invalidate("komodo_stacks")
    _log_activity("komodo", f"Deploy de {name} enviado ao Komodo")
    return {"status": "ok", "message": f"Deploy de {name} enviado ao Komodo.", "update": result}


async def _fetch_wan_ip() -> str:
    async with httpx.AsyncClient(timeout=2.5) as client:
        r = await client.get("https://api.ipify.org")
        r.raise_for_status()
        return r.text.strip()


@app.get("/api/network")
async def get_network_info():
    try:
        # IP público muda raramente: 10 min. Falha não entra no cache.
        wan_ip = await _cached_async("wan_ip", 600, _fetch_wan_ip)
    except Exception:
        wan_ip = "Indisponível"

    lan_ip = admin_sync.read_setting("LAN_IP") or None
    tailscale_ip = admin_sync.read_setting("TAILSCALE_IP") or None
    return {
        "wan_ip": wan_ip,
        "lan_ip": lan_ip,
        "tailscale_ip": tailscale_ip,
        "tailscale_status": "connected" if tailscale_ip else "not_configured",
        "interfaces": METRICS["net"],
        "history": METRICS["net_history"],
        "sampled_at": METRICS["sampled_at"],
    }


async def _fetch_dns_status() -> dict:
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


@app.get("/api/dns/status")
async def get_dns_status():
    return await _cached_async("dns", 30, _fetch_dns_status)


@app.get("/api/containers/{name}/logs")
def get_container_logs(name: str, tail: int = Query(100, ge=10, le=5000), full: bool = Query(False)):
    try:
        client = docker.from_env()
        container = client.containers.get(name)
        logs = container.logs(tail="all" if full else tail).decode("utf-8", errors="replace")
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
                now = app_control.usage_from_stats(c.stats(stream=False))
                mem_mb = round(now["memory_bytes"] / (1024 * 1024), 1)
                cpu_pct = now["cpu_percent"]
            except Exception:
                pass
        return {
            "name": c.name,
            "status": c.status,
            "cpu_percent": cpu_pct,
            "memory_mb": mem_mb,
            "image": c.attrs["Config"]["Image"],
            "networks": list(c.attrs.get("NetworkSettings", {}).get("Networks", {}).keys()),
            "mounts": [m.get("Destination") for m in c.attrs.get("Mounts", [])],
            "labels": c.labels,
        }
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc))


def _installed_container_names() -> set[str]:
    try:
        client = docker.from_env()
        return {c.name.lower() for c in client.containers.list(all=True)}
    except Exception:
        return set()


def _has_authelia() -> Optional[bool]:
    """O Traefik só atende authelia@docker se um container ligado criar esse middleware. None: não deu para saber."""
    try:
        return app_options.creates_authelia(c.labels for c in docker.from_env().containers.list())
    except Exception:
        return None


# Precisa vir antes de /api/catalog/{app_id}, que aceitaria "suggestions" como id.
@app.get("/api/catalog/suggestions")
def get_catalog_suggestions(response: Response, count: int = Query(6, ge=1, le=24)):
    response.headers["Cache-Control"] = "no-store"
    picked = pick_suggestions(CATALOG_CACHE, _installed_container_names(), count)
    return {"apps": [{**a, "installed": False} for a in picked]}


@app.get("/api/catalog/{app_id}")
def get_catalog_app(app_id: str):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,80}", app_id):
        raise HTTPException(status_code=400, detail="Identificador de app inválido")
    item = next((a for a in CATALOG_CACHE if a["id"] == app_id), None)
    if item is None:
        raise HTTPException(status_code=404, detail="App não encontrado no catálogo")
    det = _known_app(app_id)
    installed = any(app_id in cname for cname in _installed_container_names())
    return {
        **item,
        "installed": installed,
        "volumes_known": "volumes" in det,
        **{k: det.get(k) for k in ("formats", "variants", "summary", "version", "needs", "origin", "compose_url", "screenshots")},
    }


@app.get("/api/catalog")
def get_catalog(
    q: str = Query("", description="Filtro de busca"),
    category: str = Query("", description="Filtro de categoria"),
    page: int = Query(1, ge=1),
    per_page: int = Query(24, ge=0, le=100, description="0: todos"),
    sort: Literal["", "az", "za"] = Query("", description="Vazio: destaques e apps conferidos primeiro"),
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
    if sort:
        filtered = sorted(filtered, key=lambda a: a["name"].lower(), reverse=sort == "za")
    else:
        # sorted é estável: dentro de cada grupo continua a ordem do índice.
        filtered = sorted(filtered, key=lambda a: (a["id"] not in FEATURED_IDS, not a["description"], not a["image"]))

    total = len(filtered)
    per_page = per_page or max(1, total)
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
        "authelia": _has_authelia() if DOMAIN else None,
    }


def _extract_container_url(c) -> str:
    for k, v in (c.labels or {}).items():
        if k.startswith("traefik.http.routers.") and k.endswith(".rule"):
            m = re.search(r"Host\(`([^`]+)`\)", str(v))
            # Sem domínio o rótulo fica como "komodo.": vale a porta publicada.
            if m and not m.group(1).endswith("."):
                return f"https://{m.group(1)}"
    scheme, port = _direct_port(c)
    # Sem LAN_IP não dá para montar um link que funcione fora do host.
    lan_ip = admin_sync.read_setting("LAN_IP")
    return f"{scheme}://{lan_ip}:{port}" if port and lan_ip else ""


def _direct_port(c) -> tuple[str, Optional[int]]:
    """Porta para abrir por IP. Há apps que por IP só funcionam na porta HTTPS deles, com certificado próprio."""
    secure = _app_details(c.name).get("https_port")
    port = app_control.published_port(c.attrs, secure) if secure else None
    return ("https", port) if port else ("http", app_control.published_port(c.attrs))


def _build_containers():
    try:
        client = docker.from_env()
        containers = client.containers.list(all=True)
        icon_ids, icon_images = ICON_IDS, app_icons.by_image(_all_app_details())
        return {
            "containers": [
                {
                    "name": c.name,
                    "image": c.attrs["Config"]["Image"],
                    "status": c.status,
                    "project": c.labels.get("com.docker.compose.project", "avulso"),
                    "networks": list(c.attrs.get("NetworkSettings", {}).get("Networks", {}).keys()),
                    "url": _extract_container_url(c),
                    "port": _direct_port(c)[1],
                    "health": app_control.health(c.attrs),
                    "icon": app_icons.icon_id(c.name, c.attrs["Config"]["Image"], icon_ids, icon_images),
                    "finished": app_control.finished(c.attrs, c.status),
                    "service": c.labels.get("com.docker.compose.service", ""),
                }
                for c in containers
                if host_helper.LABEL not in c.labels
            ]
        }
    except Exception as exc:
        return {"containers": [], "error": str(exc)}


@app.get("/api/containers")
def get_containers():
    # Lista do Docker: 5 s (o painel atualiza com frequência); ações invalidam o cache.
    return _cached_sync("containers", 5, _build_containers)


ROUTES_HEALTH_CACHE: dict[str, tuple[float, dict]] = {}


async def _check_route_health(url: str) -> dict:
    now = time.time()
    cached = ROUTES_HEALTH_CACHE.get(url)
    if cached and (now - cached[0]) < 60:
        return cached[1]
    try:
        async with httpx.AsyncClient(timeout=2.0, follow_redirects=True) as client:
            r = await client.get(url)
            res = {"ok": app_route.responds(r.status_code), "code": r.status_code}
    except Exception:
        res = {"ok": False, "code": 0}
    ROUTES_HEALTH_CACHE[url] = (now, res)
    return res


async def _build_routes():
    if not DOMAIN:
        # Só por IP: o Traefik não sobe e os apps publicam portas.
        return {"routes": []}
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
            if not m:
                continue  # Regra interna, como o redirecionamento para HTTPS: não é um app.
            host = m.group(1)
            url = f"https://{host}" if host else ""
            app_name = r.get("name", "").split("@")[0]
            routes.append({
                "name": app_name,
                "host": host,
                "url": url,
                "rule": rule,
                "ratelimit": any(str(m).split("@")[0] == f"{app_name}-ratelimit" for m in r.get("middlewares", [])),
                "geoblock": any(str(m).split("@")[0] == f"{app_name}-geoblock" for m in r.get("middlewares", [])),
            })
            tasks.append(_check_route_health(url) if url else asyncio.sleep(0, result={"ok": False, "code": 0}))

        health_results = await asyncio.gather(*tasks)
        for route, h in zip(routes, health_results):
            route["ok"] = h["ok"]
            route["http_code"] = h["code"]
        return {"routes": routes}
    except Exception as exc:
        return {"routes": [], "error": str(exc)}


@app.get("/api/routes")
async def get_traefik_routes():
    # Routers do Traefik: 15 s. Mudanças de middleware invalidam o cache (ver _patch_app).
    return await _cached_async("routes", 15, _build_routes)


# Containers da própria plataforma: parar/reiniciar aqui derrubaria o painel ou o GitOps.
PROTECTED_CONTAINERS = {
    "verticelab-ui",
    "verticelab-traefik",
    "verticelab-cloudflared",
    "verticelab-komodo-core",
    "verticelab-komodo-periphery",
}


@app.post("/api/containers/{name}/action")
def container_action(request: Request, name: str, action: str = Query(..., pattern="^(start|stop|restart)$")):
    actor = _require_admin(request)
    if name.lower() in PROTECTED_CONTAINERS and action in ("stop", "restart"):
        raise HTTPException(
            status_code=409,
            detail=f"{name} é um serviço da plataforma e não pode ser {action}ado pela UI.",
        )
    _refuse_during_backup(name)
    try:
        client = docker.from_env()
        c = client.containers.get(name)
        getattr(c, action)()
        _invalidate("containers")
        _log_activity("container", f"{action.upper()} em {name} ({actor['username']})")
        return {"status": "ok", "message": f"Container {name}: {action} executado."}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


ACTION_DONE = {"start": "iniciado", "stop": "parado", "restart": "reiniciado", "pause": "pausado", "unpause": "retomado"}


@app.post("/api/apps/{name}/action")
def app_action(request: Request, name: str, action: str = Query(..., pattern="^(start|stop|restart|pause|unpause)$")):
    """Inicia, para ou reinicia todos os containers de um app."""
    actor = _require_admin(request)
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    _refuse_during_backup(name)
    try:
        changed = app_control.act(docker.from_env(), name, action)
    except app_control.AppError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    except (docker.errors.DockerException, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Docker indisponível: {exc}")
    finally:
        # Também na falha: parte dos containers pode ter mudado.
        _invalidate("containers")
        ROUTES_HEALTH_CACHE.clear()
        _invalidate("routes")
    if changed:
        _log_activity("app", f"{name} {ACTION_DONE[action]} por {actor['username']}")
    return {"status": "ok", "message": f"{name} {ACTION_DONE[action]}."}


@app.get("/api/apps/{name}/usage")
def app_usage(name: str):
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    try:
        return app_control.usage(docker.from_env(), name)
    except app_control.AppError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    except (docker.errors.DockerException, OSError) as exc:
        raise HTTPException(status_code=502, detail=f"Docker indisponível: {exc}")


# ---------- Atalhos externos do Início ----------
class ShortcutCreate(BaseModel):
    name: str
    url: str


@app.get("/api/shortcuts")
def list_shortcuts():
    return {"shortcuts": shortcuts.read()}


@app.post("/api/shortcuts")
def create_shortcut(req: ShortcutCreate, request: Request):
    actor = _require_admin(request)
    try:
        item = shortcuts.add(req.name, req.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("atalho", f"{item['name']} criado por {actor['username']}")
    return item


@app.delete("/api/shortcuts/{item_id}")
def delete_shortcut(item_id: str, request: Request):
    actor = _require_admin(request)
    try:
        name = shortcuts.remove(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Este atalho já foi removido.")
    _log_activity("atalho", f"{name} removido por {actor['username']}")
    return {"message": f"Atalho {name} removido."}


# ---------- Variáveis de ambiente (infra/.env) ----------
ENV_LOCKED_KEYS = {admin_sync.INSTALLED_AT_KEY, "VERTICELAB_HOST_INFRA"}
ENV_SECRET_HINTS = ("PASSWORD", "SECRET", "TOKEN", "PASSKEY", "API_KEY")
ENV_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


class EnvUpdate(BaseModel):
    value: str


class EnvRecreate(BaseModel):
    container: str
    password: str


def _env_is_secret(key: str) -> bool:
    return any(hint in key for hint in ENV_SECRET_HINTS)


class CredentialSave(BaseModel):
    value: str = ""  # vazio apaga o valor salvo
    label: str = ""  # só para credencial nova


class CredentialReveal(BaseModel):
    password: str


def _credential_error(exc: ValueError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@app.get("/api/credentials")
def credentials_list(request: Request):
    _require_admin(request)
    return {"items": _db(credentials.list_items)}


@app.post("/api/credentials/{name}/reveal")
def credentials_reveal(name: str, req: CredentialReveal, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        credentials.check_name(name)
    except ValueError as exc:
        raise _credential_error(exc)
    value = _db(credentials.reveal, name)
    # O registro guarda quem viu, nunca o valor.
    _log_activity("configuração", f"credencial {name} visualizada por {actor['username']}")
    return {"name": name, "value": value}


@app.put("/api/credentials/{name}")
def credentials_save(name: str, req: CredentialSave, request: Request):
    actor = _require_admin(request)
    try:
        value = credentials.validate(name, req.value, req.label)
    except ValueError as exc:
        raise _credential_error(exc)
    meta = _db(credentials.save, name, value, req.label, actor["username"])
    if name == "github_token":
        # O token também vale para o infra/.env, que o próprio painel lê ao reiniciar.
        admin_sync._update_env({"GITHUB_TOKEN": value})
        _load_platform_config()
    action = "apagada" if not value else "alterada"
    _log_activity("configuração", f"credencial {name} {action} por {actor['username']} (valor não registrado)")
    return {"name": name, "has_value": bool(value), "updated_by": meta["updated_by"], "updated_at": meta["updated_at"]}


@app.delete("/api/credentials/{name}")
def credentials_delete(name: str, request: Request):
    actor = _require_admin(request)
    if name in credentials.BUILTIN:
        raise HTTPException(status_code=400, detail="Credencial embutida: só é possível limpar o valor.")
    try:
        credentials.check_name(name)
    except ValueError as exc:
        raise _credential_error(exc)
    _db(credentials.delete, name)
    _log_activity("configuração", f"credencial {name} apagada por {actor['username']}")
    return {"status": "deleted"}


def _mirror_env_to_git(message: str) -> None:
    """Grava as variáveis do infra/.env sem segredo no repositório de apps, como uma versão nova.

    Segredos nunca entram no Git. Se o repositório não estiver pronto ou o envio falhar, só registra
    no histórico de atividade: a alteração já foi salva no infra/.env e não é desfeita por isso.
    """
    if not (REPO_DIR / ".git").exists():
        return
    lines = [
        f"{key}={value}"
        for key, value in sorted(admin_sync._read_env().items())
        if key not in ENV_LOCKED_KEYS and not _env_is_secret(key)
    ]
    try:
        with _repo_lock:
            target = REPO_DIR / "infra" / "variaveis.env"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                "# Variáveis do infra/.env sem segredos. Senhas e tokens ficam só no servidor.\n" + "\n".join(lines) + "\n",
                encoding="utf-8",
            )
            _run_git(["add", str(target.relative_to(REPO_DIR))], cwd=REPO_DIR)
            staged = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=str(REPO_DIR))
            if staged.returncode == 0:
                return
            _commit_and_push(message)
    except (HTTPException, OSError) as exc:
        _log_activity("configuração", f"variáveis não gravadas no Git: {getattr(exc, 'detail', exc)}")


@app.get("/api/env")
def env_list(request: Request):
    _require_admin(request)
    items = []
    for key, value in sorted(admin_sync._read_env().items()):
        if key in ENV_LOCKED_KEYS:
            continue
        secret = _env_is_secret(key)
        items.append({
            "key": key,
            "secret": secret,
            "has_value": bool(value.strip()),
            # Segredos nunca saem da API: a tela mostra só se há valor salvo.
            "value": "" if secret else value,
        })
    return {"items": items}


@app.put("/api/env/{key}")
def env_update(key: str, req: EnvUpdate, request: Request):
    actor = _require_admin(request)
    if key in ENV_LOCKED_KEYS or not ENV_KEY_RE.match(key):
        raise HTTPException(status_code=400, detail="Variável não editável.")
    if key not in admin_sync._read_env():
        raise HTTPException(status_code=404, detail="Variável não encontrada no infra/.env.")
    value = req.value.strip()
    if "\n" in value or "\r" in value:
        raise HTTPException(status_code=400, detail="O valor não pode ter quebra de linha.")
    if _env_is_secret(key) and not value:
        # Campo de segredo vazio mantém o valor salvo.
        return {"status": "ok", "message": "Valor mantido."}
    config_history.before_change(actor["username"])
    admin_sync.write_setting(key, value)
    config_history.record_change(actor["username"], f"{key} alterada")
    _log_activity("configuração", f"variável {key} alterada (valor não registrado)")
    _mirror_env_to_git(f"Variável {key} alterada no infra/.env")
    return {"status": "ok", "message": f"{key} salva. Reinicie o serviço para aplicar."}


@app.get("/api/env/history")
def env_history(request: Request):
    _require_admin(request)
    return config_history.view()


@app.get("/api/env/history/compare")
def env_history_compare(a: str, b: str, request: Request):
    """Diferença entre duas versões do infra/.env. Segredos aparecem só como alterados, sem valor."""
    _require_admin(request)
    try:
        changes = config_history.compare(a, b)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    items = []
    for change in changes:
        if change["key"] in ENV_LOCKED_KEYS:
            continue
        secret = _env_is_secret(change["key"])
        items.append({
            "key": change["key"],
            "secret": secret,
            "before": ("•••" if change["before"] is not None else None) if secret else change["before"],
            "after": ("•••" if change["after"] is not None else None) if secret else change["after"],
        })
    return {"items": items}


@app.post("/api/env/history/{direction}")
def env_history_move(direction: str, request: Request):
    actor = _require_admin(request)
    if direction not in ("back", "forward"):
        raise HTTPException(status_code=400, detail="Use back ou forward.")
    try:
        version = config_history.move(direction)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    _log_activity("configuração", f"infra/.env {'voltou' if direction == 'back' else 'avançou'} para a versão {version['id']}")
    _mirror_env_to_git(f"Versão do infra/.env {'voltou' if direction == 'back' else 'avançou'} para {version['id']}")
    return {"status": "ok", "message": "Versão aplicada no infra/.env. Recrie o serviço para aplicar os valores."}


@app.post("/api/env/recreate")
def env_recreate(req: EnvRecreate, request: Request):
    """Voltar aos valores de instalação (Limpeza): recria o serviço pelo Compose com o infra/.env atual."""
    actor = _require_admin(request)
    if not authn.check_credentials(actor["username"], req.password):
        raise HTTPException(status_code=403, detail="Senha incorreta.")
    try:
        c = docker.from_env().containers.get(req.container)
    except docker.errors.NotFound:
        raise HTTPException(status_code=404, detail="Container não encontrado.")
    project = c.labels.get("com.docker.compose.project", "")
    service = c.labels.get("com.docker.compose.service", "")
    if project != "verticelab" or not service:
        raise HTTPException(status_code=409, detail="Este container não faz parte da infra do VerticeLab; reinicie-o pela lista de containers.")
    try:
        infra_apply.infra_dir()
    except RuntimeError:
        raise HTTPException(status_code=500, detail="docker-compose.yml ou .env não encontrado no infra.")
    if service == infra_apply.UI_CONTAINER:
        try:
            infra_apply.recreate_ui()
        except Exception as exc:
            print(f"[configuração] falha ao recriar o painel: {type(exc).__name__}: {exc}", flush=True)
            raise HTTPException(status_code=500, detail="Não foi possível recriar o painel. Veja os logs do verticelab-ui.")
        _log_activity("configuração", "Limpeza: painel em recriação com as variáveis atuais")
        return {"status": "queued", "message": "O painel será recriado em instantes. Recarregue a página em cerca de 20 segundos."}
    if service == "kopia":
        try:
            admin_sync.check_kopia_recreate(c)
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=f"Kopia não recriado: {exc}.")
    try:
        result = infra_apply.run_compose("up", "-d", "--force-recreate", "--no-deps", service)
    except (OSError, subprocess.TimeoutExpired):
        raise HTTPException(status_code=500, detail=f"Falha ao recriar {service}. Veja os logs do container.")
    _invalidate("containers")
    _log_activity("configuração", f"Limpeza: serviço {service} recriado com as variáveis atuais (código {result.returncode})")
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Falha ao recriar {service}. Veja os logs do container.")
    return {"status": "ok", "message": f"{service} recriado com as variáveis atuais."}


@app.get("/api/activity")
def get_activity(request: Request, limit: int = Query(30, ge=0, le=100), before: Optional[int] = None,
                 search: str = Query("", max_length=80)):
    hide = () if _is_admin(request) else ADMIN_ACTIVITY
    return {"activity": HISTORY.activity(limit, before, search.strip(), hide=hide)}


# --- Rede, Sistema e Backups (equivalentes às abas do Atrio) ---

@app.get("/api/settings/network")
def get_network_settings():
    tailscale_ip = admin_sync.read_setting("TAILSCALE_IP")
    return {
        "ui_port": os.getenv("VERTICELAB_UI_PORT", "").strip() or None,
        "lan_ip": admin_sync.read_setting("LAN_IP") or None,
        "tailscale_ip": tailscale_ip or None,
        "tailscale_status": "connected" if tailscale_ip else "not_configured",
    }


class NetworkDiagramUpdate(BaseModel):
    devices: list[dict]


@app.get("/api/network/diagram")
def get_network_diagram(request: Request):
    _require_session(request)
    devices = network_diagram.load(_db(setupdb.get_config).get("network_diagram"))
    return {"devices": devices, "kinds": network_diagram.KINDS}


@app.put("/api/network/diagram")
def put_network_diagram(body: NetworkDiagramUpdate, request: Request):
    _require_admin(request)
    try:
        devices = network_diagram.validate(body.devices)
    except network_diagram.DiagramError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _db(setupdb.set_config, {"network_diagram": network_diagram.dump(devices)})
    _log_activity("rede", f"diagrama de rede com {len(devices)} dispositivo(s)")
    return {"devices": devices}


# --- Administração do host (ações fixas, ver host_admin.py) ---

class HostnameUpdate(BaseModel):
    hostname: str


class TimezoneUpdate(BaseModel):
    timezone: str


class HostConfirm(BaseModel):
    password: str


class AutoUpdates(HostConfirm):
    enabled: bool


class ServiceRestart(HostConfirm):
    service: str


class DockerCleanup(HostConfirm):
    unused_images: bool = False


class PowerRequest(HostConfirm):
    action: str


def _confirm_admin(request: Request, password: str) -> dict:
    """Administrador que digitou a própria senha agora. Conta como login para o bloqueio de tentativas."""
    actor = _require_admin(request)
    ip = _client_ip(request)
    if authn.is_locked(ip):
        raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde 5 minutos.")
    if not authn.check_credentials(actor["username"], password):
        authn.register_failure(ip)
        raise HTTPException(status_code=403, detail="Senha incorreta.")
    authn.clear_failures(ip)
    return actor


def _host_action(message: str, fn, *args) -> dict:
    try:
        fn(*args)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": message}


@app.get("/api/host/admin")
def host_admin_state(request: Request):
    _require_admin(request)
    try:
        return {**host_admin.state(), "audit": host_admin.audit()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.put("/api/host/hostname")
def host_set_hostname(req: HostnameUpdate, request: Request):
    actor = _require_admin(request)
    name = req.hostname.strip().lower()
    return _host_action(f"Nome do servidor alterado para {name}.", host_admin.set_hostname, actor["username"], name)


@app.put("/api/host/timezone")
def host_set_timezone(req: TimezoneUpdate, request: Request):
    actor = _require_admin(request)
    zone = req.timezone.strip()
    return _host_action(f"Fuso horário alterado para {zone}.", host_admin.set_timezone, actor["username"], zone)


@app.post("/api/host/updates/check")
def host_check_updates(request: Request):
    actor = _require_admin(request)
    return _host_action("Lista de atualizações renovada.", host_admin.check_updates, actor["username"])


@app.post("/api/host/updates/install")
def host_install_updates(req: HostConfirm, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action("Atualização iniciada.", host_admin.install_updates, actor["username"])


@app.put("/api/host/updates/automatic")
def host_auto_updates(req: AutoUpdates, request: Request):
    actor = _confirm_admin(request, req.password)
    message = "Ligando as atualizações automáticas." if req.enabled else "Atualizações automáticas desligadas."
    return _host_action(message, host_admin.set_auto_updates, actor["username"], req.enabled)


@app.get("/api/host/certificados-portas")
def host_certs_ports(request: Request):
    _require_admin(request)
    return host_certs.estado()


@app.get("/api/host/arquivos-orfaos")
def host_orphan_files(request: Request):
    _require_admin(request)
    try:
        return host_orphans.orfaos()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"não consegui listar as pastas: {exc}")


@app.get("/api/host/logs-tamanho")
def host_logs_size(request: Request):
    _require_admin(request)
    try:
        return host_logs.tamanhos()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"não consegui medir os logs: {exc}")


@app.get("/api/host/conferencias")
def host_checks(request: Request):
    _require_admin(request)
    try:
        return host_checks_mod.conferencias()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"não consegui conferir: {exc}")


@app.get("/api/host/services")
def host_services(request: Request):
    _require_admin(request)
    try:
        return {"services": host_admin.services()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/host/services/restart")
def host_restart_service(req: ServiceRestart, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"{req.service} reiniciado.", host_admin.restart_service, actor["username"], req.service)


@app.get("/api/host/logs")
def host_logs(request: Request, service: str = "", errors: bool = False):
    _require_admin(request)
    try:
        return {"lines": host_admin.logs(service, errors)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/host/disk-usage")
def host_disk_usage(request: Request):
    _require_admin(request)
    return disk_usage.view()


@app.post("/api/host/disk-usage")
def host_disk_usage_start(request: Request):
    _require_admin(request)
    try:
        disk_usage.start()
    except docker.errors.DockerException as exc:
        print(f"[espaço] Docker indisponível: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")
    return disk_usage.view()


@app.get("/api/host/disk-usage/files")
def host_disk_usage_files(request: Request, path: str):
    _require_admin(request)
    try:
        return {"path": path, "files": disk_usage.top_files(path)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except TimeoutError:
        raise HTTPException(status_code=504, detail="A pasta é grande demais para listar agora. Tente de novo depois.")
    except docker.errors.DockerException as exc:
        print(f"[espaço] Docker indisponível: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")


@app.get("/api/host/docker")
def host_docker_usage(request: Request):
    _require_admin(request)
    try:
        return host_admin.docker_usage()
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.post("/api/host/docker/clean")
def host_docker_clean(req: DockerCleanup, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        summary = host_admin.clean_docker(actor["username"], req.unused_images)
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": f"Limpeza concluída: {summary}."}


class CleanupRun(HostConfirm):
    item: str


@app.get("/api/host/cleanup")
def host_cleanup_preview(request: Request):
    _require_admin(request)
    return {"items": host_admin.cleanup_preview()}


@app.post("/api/host/cleanup/run")
def host_cleanup_run(req: CleanupRun, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        summary = host_admin.clean(actor["username"], req.item)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": f"Limpeza concluída: {summary}."}
class TuningApply(HostConfirm):
    id: str


@app.get("/api/host/tuning")
def host_tuning(request: Request):
    _require_admin(request)
    try:
        return {"items": host_admin.tuning()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@app.post("/api/host/tuning/apply")
def host_tuning_apply(req: TuningApply, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action("Ajuste aplicado. Confira o registro do servidor.", host_admin.apply_tuning, actor["username"], req.id)


class OrphanDelete(HostConfirm):
    name: str


@app.post("/api/host/orphans/delete")
def host_orphan_delete(req: OrphanDelete, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"Pasta {req.name} apagada.", host_admin.delete_orphan, actor["username"], req.name)


import host_storage


class UnifyMove(HostConfirm):
    path: str


@app.get("/api/host/storage")
def host_storage_view(request: Request):
    _require_admin(request)
    try:
        return {"folders": host_storage.metadata(), "unify": host_storage.unify_plan()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    except docker.errors.DockerException:
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")


@app.post("/api/host/unify/apply")
def host_unify_apply(req: UnifyMove, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"Pasta {req.path} movida para /srv/stacks.", host_storage.unify_apply, actor["username"], req.path)


# --- Atualização do próprio VerticeLab pelas releases (ver panel_update.py) ---

class PanelInstall(HostConfirm):
    tag: str


# --- União de volumes com mergerfs (ver host_union.py). Só administrador; montar e desmontar pedem a senha ---

class UnionPlan(BaseModel):
    branches: list[str]
    target: str


class UnionMount(UnionPlan, HostConfirm):
    token: str


class UnionUnmount(HostConfirm):
    target: str


@app.get("/api/host/union")
def host_union_state(request: Request):
    _require_admin(request)
    try:
        return host_union.state()
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@app.post("/api/host/union/plan")
def host_union_plan(req: UnionPlan, request: Request):
    _require_admin(request)
    try:
        return host_union.plan(req.branches, req.target)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/host/union/mount")
def host_union_mount(req: UnionMount, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(
        f"União criada em {req.target}.", lambda: host_union.mount(actor["username"], req.branches, req.target, req.token)
    )


@app.post("/api/host/union/unmount")
def host_union_unmount(req: UnionUnmount, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"União desfeita em {req.target}.", host_union.unmount, actor["username"], req.target)


@app.get("/api/host/panel-update")
def panel_update_state(request: Request):
    _require_admin(request)
    return panel_update.view()


@app.post("/api/host/panel-update/check")
def panel_update_check(request: Request):
    _require_admin(request)
    try:
        return panel_update.verificar()
    except panel_update.UpdateError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@app.post("/api/host/panel-update/install")
def panel_update_install(req: PanelInstall, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        panel_update.instalar(req.tag, actor["username"])
    except panel_update.UpdateError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": "Atualização do VerticeLab iniciada. O painel pode ficar fora do ar por alguns minutos."}


@app.get("/api/host/release-notes")
def release_notes_view(request: Request):
    _require_session(request)
    return release_notes.view()


@app.post("/api/host/power")
def host_power(req: PowerRequest, request: Request):
    actor = _confirm_admin(request, req.password)
    done = "O servidor vai reiniciar em alguns segundos." if req.action == "restart" else "O servidor vai desligar em alguns segundos."
    return _host_action(done, host_admin.power, actor["username"], req.action)


# Arquivos do servidor: rotas em files_api.py; o erro de arquivo vale para o app inteiro.
@app.exception_handler(host_files.FilesError)
def files_error(request: Request, exc: host_files.FilesError):
    return JSONResponse({"detail": str(exc), "code": exc.code}, status_code=exc.status)


BACKUP_DIR = Path(os.getenv("VERTICELAB_BACKUP_DIR", "/var/lib/verticelab/backups"))
BACKUP_SOURCES = [Path(os.getenv("VERTICELAB_AUTH_FILE", "/var/lib/verticelab/auth.json"))]


@app.get("/api/backups")
def list_backups():
    items = []
    if BACKUP_DIR.exists():
        for p in sorted(BACKUP_DIR.glob("verticelab-*.tar.gz"), reverse=True):
            st = p.stat()
            items.append({
                "name": p.name,
                "size": st.st_size,
                "created": time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime)),
            })
    return {"dir": str(BACKUP_DIR), "backups": items}


@app.post("/api/backups")
def create_backup():
    try:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        target = BACKUP_DIR / f"verticelab-{time.strftime('%Y%m%d-%H%M%S')}.tar.gz"
        with tarfile.open(target, "w:gz") as tar:
            for src in BACKUP_SOURCES:
                if src.exists():
                    tar.add(src, arcname=src.name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Falha no backup: {exc}")
    _log_activity("backup", f"Backup criado: {target.name}")
    return {"status": "ok", "name": target.name}


@app.get("/api/history")
def get_deploy_history():
    if not REPO_DIR.exists():
        return {"history": []}
    try:
        out = _run_git(["log", "-n", "15", "--pretty=format:%h|%cI|%s"], cwd=REPO_DIR)
        items = []
        for line in out.splitlines():
            parts = line.split("|", 2)
            if len(parts) == 3:
                items.append({"hash": parts[0], "date": parts[1], "message": parts[2]})
        return {"history": items}
    except Exception:
        return {"history": []}


# ---------- GitOps por app: drift, linha do tempo, diff e backup ----------
# Fontes reais apenas: repositório clonado (REPO_DIR), Docker e log de atividade.
# Quando uma fonte não existe, a resposta diz isso em vez de inventar dado.

HASH_RE = re.compile(r"^[0-9a-f]{7,40}$")


def _norm_image(ref: str) -> str:
    ref = (ref or "").strip()
    for prefix in ("docker.io/library/", "docker.io/", "library/"):
        if ref.startswith(prefix):
            ref = ref[len(prefix):]
    return ref


def _app_service_images(app_name: str) -> dict[str, str]:
    path = REPO_DIR / APPS_DIR / app_name / "docker-compose.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    services = data.get("services") or {}
    return {svc: str(cfg.get("image", "")) for svc, cfg in services.items() if isinstance(cfg, dict)}


def _repo_commits(app_name: str, limit: int = 10) -> list[dict]:
    out = _run_git(
        ["log", f"-n{limit}", "--pretty=format:%h|%cI|%an|%s", "--", f"{APPS_DIR}/{app_name}"],
        cwd=REPO_DIR,
    )
    commits = []
    for line in out.splitlines():
        parts = line.split("|", 3)
        if len(parts) == 4:
            commits.append({"hash": parts[0], "date": parts[1], "author": parts[2], "message": parts[3]})
    return commits


# ---------- Notificações: canais e alertas periódicos ----------

class AiConnectionIn(BaseModel):
    name: Optional[str] = None
    kind: Optional[str] = None
    base_url: Optional[str] = None
    model: Optional[str] = None
    api_key: Optional[str] = None  # ausente ou null mantém; "" remove; texto troca


@app.get("/api/ai/connections")
def ai_connections_list(request: Request):
    _require_admin(request)
    return ai_connections.public_view()


@app.post("/api/ai/connections")
def ai_connections_create(req: AiConnectionIn, request: Request):
    _require_admin(request)
    try:
        view = ai_connections.create(req.model_dump(exclude_none=True))
    except ai_providers.ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("IA", f"conexão {view['name']} criada")
    return ai_connections.check(view["id"])


@app.put("/api/ai/connections/{conn_id}")
def ai_connections_update(conn_id: str, req: AiConnectionIn, request: Request):
    _require_admin(request)
    try:
        view = ai_connections.update(conn_id, req.model_dump(exclude_unset=True))
    except KeyError:
        raise HTTPException(status_code=404, detail="Conexão não encontrada.")
    except ai_providers.ConfigError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("IA", f"conexão {view['name']} alterada")
    return ai_connections.check(view["id"])


@app.delete("/api/ai/connections/{conn_id}")
def ai_connections_delete(conn_id: str, request: Request):
    _require_admin(request)
    try:
        ai_connections.delete(conn_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Conexão não encontrada.")
    _log_activity("IA", "conexão removida")
    return {"status": "ok"}


@app.post("/api/ai/connections/{conn_id}/check")
def ai_connections_check(conn_id: str, request: Request):
    _require_admin(request)
    try:
        return ai_connections.check(conn_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Conexão não encontrada.")


@app.on_event("startup")
def start_ai_connections_loop():
    threading.Thread(target=ai_connections.run_loop, daemon=True, name="ai-connections").start()


class NotifyUpdate(BaseModel):
    enabled: Optional[bool] = None
    bot_token: Optional[str] = None
    chat_id: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    topic: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    server: Optional[str] = None
    token: Optional[str] = None


def _is_admin(request: Request) -> bool:
    actor = _require_session(request)
    return authn.user_role(authn.get_user(actor["username"]) or {}) == "admin"


def _require_admin(request: Request) -> dict:
    actor = _require_session(request)
    if not _is_admin(request):
        raise HTTPException(status_code=403, detail="Só administradores alteram isto.")
    return actor


@app.get("/api/notifications/channels")
def notify_channels(request: Request):
    _require_session(request)
    return notify.public_view()


@app.put("/api/notifications/channels/{channel}")
def notify_update(channel: str, req: NotifyUpdate, request: Request):
    _require_admin(request)
    values = req.model_dump(exclude_none=True)
    try:
        notify.update_channel(channel, values)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("notificações", f"canal {channel} atualizado")
    return notify.public_view()


@app.post("/api/notifications/test/{channel}")
def notify_test(channel: str, request: Request):
    _require_admin(request)
    try:
        notify.send_test(channel)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Falha no teste: {exc}")
    _log_activity("notificações", f"teste enviado pelo canal {channel}")
    return {"status": "ok"}


@app.get("/api/notifications/push/key")
def notify_push_key(request: Request):
    _require_session(request)
    return {"public_key": notify.ensure_vapid()}


@app.post("/api/notifications/push/subscribe")
def notify_push_subscribe(sub: dict, request: Request):
    _require_session(request)
    try:
        notify.add_push_subscription(sub)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"status": "ok"}


ALERT_SETTINGS = alerts.Settings()
ALERTS = alerts.Tracker(HISTORY, time.time())
ALERTS_NOW: list[dict] = []  # condições da última leitura, para o sino e a tela
ALERT_INTERVAL = 30
SMART_CHECK_AGE = 3600
_smart_checked = 0.0
_channel_errors: dict[str, str] = {}


def _smart_alerts(now: float) -> tuple[list[dict], bool]:
    """Grava o que mudou no SMART e devolve (discos com problema, se todos deram para ler)."""
    global _smart_checked
    read_at, disks = host_disks.smart_latest(SMART_CHECK_AGE)
    if disks and read_at != _smart_checked:
        saved = True
        for disk in disks:
            reading = alerts.smart_reading(disk)
            if not reading:
                continue
            key, before = alerts.disk_id(disk), HISTORY.smart_last(alerts.disk_id(disk))
            if reading != before:
                changes, worse = alerts.smart_changes(before, reading)
                try:
                    HISTORY.save_smart(key, reading, "; ".join(changes), worse, now)
                except sqlite3.Error as exc:
                    print(f"[historico] não gravou o SMART: {exc}", flush=True)
                    saved = False
        if not saved:
            read_at = _smart_checked  # Tenta de novo no próximo ciclo.
        _smart_checked = read_at
    readable = bool(disks) and not any(d["state"] in ("standby", "error") for d in disks)
    return alerts.smart_conditions(disks, HISTORY.smart_log(), now), readable


def _alert_conditions(settings: dict, now: float) -> tuple[list[dict], tuple[str, ...]]:
    """(problemas de agora, tipos que não deu para ler)."""
    unread = []
    metrics = get_system_metrics()
    if metrics["disks_loading"] or metrics["disks_error"]:
        unread.append("disk")
    if metrics["sampled_at"] is None:
        unread.append("temp")
    found = alerts.host_conditions(metrics, host_disks.writable_volumes(), settings["limits"])
    containers = get_containers()
    if containers.get("error"):
        unread.append("app")
    # Parado pelo backup não é problema: o app volta sozinho em seguida.
    paused = app_backup.paused_apps()
    apps = [a for a in alerts.app_conditions(containers["containers"]) if a["app"] not in paused]
    routes = asyncio.run(_build_routes())
    if routes.get("error"):
        unread.append("service")
    found += apps + alerts.service_conditions(routes["routes"], {a["app"] for a in apps} | paused) + app_backup.alerts()
    smart, readable = _smart_alerts(now)
    if not readable:
        unread.append("smart")
    found += smart
    found = [c for c in found if settings["enabled"][c["kind"]] and not alerts.is_muted(settings["muted"], c["app"], now)]
    return found, tuple(unread)


def _channel_failed(channel: str, error: str) -> None:
    # O envio é tentado de novo a cada leitura: registra só quando o motivo muda.
    if _channel_errors.get(channel) != error:
        _channel_errors[channel] = error
        _log_activity("notificações", f"falha no canal {channel}: {error}")


def _check_alerts() -> None:
    global ALERTS_NOW
    now = time.time()
    settings = ALERT_SETTINGS.read()
    conditions, unread = _alert_conditions(settings, now)
    send = ALERTS.step(conditions, settings, now, unread)
    ALERTS_NOW = [{"key": c["key"], "kind": c["kind"], "app": c["app"], "text": c["text"], "since": history.iso(ALERTS.since(c["key"]) or now)}
                  for c in conditions]
    if not send:
        return
    host = host_info.hostname()
    lines = [c["text"] for c in send]
    text = f"{host}: {lines[0]}" if len(lines) == 1 else f"{host}: {len(lines)} alertas\n" + "\n".join(f"• {line}" for line in lines)
    if notify.dispatch_all(text, on_error=_channel_failed):
        ALERTS.mark_sent(send, now)


def _alert_loop() -> None:
    time.sleep(15)  # Dá tempo da primeira leitura do host e dos discos.
    while True:
        try:
            _check_alerts()
        except Exception as exc:
            print(f"[alertas] ciclo falhou: {type(exc).__name__}: {exc}", flush=True)
        time.sleep(ALERT_INTERVAL)


@app.on_event("startup")
def start_alert_loop():
    threading.Thread(target=_alert_loop, daemon=True, name="alert-loop").start()


class AlertSettingsUpdate(BaseModel):
    limits: Optional[dict[Literal["disk", "memory", "temp"], int]] = None
    enabled: Optional[dict[Literal["disk", "memory", "temp", "app", "service", "smart", "backup"], bool]] = None
    quiet: Optional[dict[Literal["enabled", "start", "end", "timezone"], bool | str]] = None
    wait_minutes: Optional[int] = None
    repeat_hours: Optional[int] = None


class MuteRequest(BaseModel):
    app: str = Field(min_length=1, max_length=128)
    muted: bool
    hours: int = Field(0, ge=0, le=24 * 365)  # 0: sem prazo


@app.get("/api/alerts")
def get_alerts():
    return {"alerts": [a for a in ALERTS_NOW if not ALERTS.hidden(a["key"])]}


class DeleteAlertsRequest(BaseModel):
    keys: list[str] = Field([], max_length=500)
    ids: list[int] = Field([], max_length=5000)
    all: bool = False


@app.post("/api/alerts/delete")
def delete_alerts(req: DeleteAlertsRequest, request: Request):
    """Exclui os alertas escolhidos, ou todos. Um problema que acabar e voltar gera um alerta novo."""
    actor = _require_admin(request)
    if not (req.all or req.keys or req.ids):
        raise HTTPException(status_code=400, detail="Escolha ao menos um alerta.")
    try:
        ALERTS.delete(req.keys, req.ids, req.all)
    except sqlite3.Error:
        raise HTTPException(status_code=503, detail="O histórico não pôde ser gravado agora. Confira o espaço em disco.")
    _log_activity("alertas", f"{'todos os alertas excluídos' if req.all else 'alertas excluídos'} por {actor['username']}")
    return {"ok": True}


@app.get("/api/alerts/history")
def get_alert_history(limit: int = Query(30, ge=0, le=100), before: Optional[int] = None):
    return {"alerts": HISTORY.alerts(limit, before)}


def _alert_settings_view(settings: dict) -> dict:
    now = time.time()
    muted = [{"app": app_name, "until": history.iso(until) if until else None}
             for app_name, until in sorted(settings["muted"].items()) if not until or until > now]
    return {**settings, "muted": muted, "ranges": alerts.RANGES, "quiet_now": alerts.is_quiet(settings["quiet"], now)}


@app.get("/api/alerts/settings")
def get_alert_settings():
    return _alert_settings_view(ALERT_SETTINGS.read())


@app.put("/api/alerts/settings")
def update_alert_settings(req: AlertSettingsUpdate, request: Request):
    actor = _require_admin(request)
    try:
        settings = ALERT_SETTINGS.update(req.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("alertas", f"regras alteradas por {actor['username']}")
    return _alert_settings_view(settings)


@app.put("/api/alerts/mute")
def mute_alerts(req: MuteRequest, request: Request):
    global ALERTS_NOW
    actor = _require_admin(request)
    until = (time.time() + req.hours * 3600 if req.hours else 0) if req.muted else None
    settings = ALERT_SETTINGS.mute(req.app, until)
    if req.muted:
        ALERTS_NOW = [a for a in ALERTS_NOW if a["app"] != req.app]
    period = f" por {req.hours} h" if req.muted and req.hours else ""
    _log_activity("alertas", f"{req.app} {'silenciado' if req.muted else 'voltou a avisar'}{period} por {actor['username']}")
    return _alert_settings_view(settings)


# ---------- Grupos: containers agrupados com rede Docker compartilhada (um app pode pertencer a um grupo) ----------

GROUPS_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "groups.json"
LEGACY_GROUPS_FILE = GROUPS_FILE.with_name("stacks.json")
GROUP_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")


class GroupRequest(BaseModel):
    name: str
    containers: list[str] = []


def _read_groups() -> dict:
    # Grupos gravados antes da troca de nome ficam em stacks.json: lidos e regravados em groups.json.
    source = GROUPS_FILE if GROUPS_FILE.exists() else LEGACY_GROUPS_FILE
    if not source.exists():
        return {}
    return json.loads(source.read_text(encoding="utf-8"))


def _write_groups(data: dict) -> None:
    GROUPS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = GROUPS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(GROUPS_FILE)


@app.get("/api/groups")
def groups_list(request: Request):
    _require_session(request)
    return {"groups": [{"name": k, **v} for k, v in sorted(_read_groups().items())]}


@app.post("/api/groups")
def groups_create(req: GroupRequest, request: Request):
    _require_admin(request)
    name = req.name.strip().lower()
    if not GROUP_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de grupo: 2 a 32 caracteres minúsculos, números, traço ou underline.")
    protected = [c for c in req.containers if c in PROTECTED_CONTAINERS]
    if protected:
        raise HTTPException(status_code=400, detail=f"Containers da plataforma não entram em grupos: {', '.join(protected)}")
    network = f"vl-group-{name}"
    try:
        client = docker.from_env()
        try:
            client.networks.get(network)
        except docker.errors.NotFound:
            client.networks.create(network, driver="bridge", labels={"verticelab.group": name})
        net = client.networks.get(network)
        connected, failed = [], []
        for cname in req.containers:
            try:
                container = client.containers.get(cname)
                if network not in container.attrs.get("NetworkSettings", {}).get("Networks", {}):
                    net.connect(container)
                connected.append(cname)
            except Exception as exc:
                failed.append({"container": cname, "error": str(exc)})
    except docker.errors.DockerException as exc:
        raise HTTPException(status_code=503, detail=f"Docker indisponível: {exc}")
    data = _read_groups()
    data[name] = {"network": network, "containers": connected}
    _write_groups(data)
    _invalidate("containers")
    _log_activity("grupos", f"grupo {name} com {len(connected)} container(s) em {network}")
    return {"name": name, "network": network, "connected": connected, "failed": failed}


@app.delete("/api/groups/{name}")
def groups_delete(name: str, request: Request):
    _require_admin(request)
    data = _read_groups()
    if name not in data:
        raise HTTPException(status_code=404, detail="Grupo não encontrado.")
    # A rede continua existindo, com os containers conectados: remover a rede derrubaria a comunicação.
    del data[name]
    _write_groups(data)
    _log_activity("grupos", f"grupo {name} removida da lista (rede mantida)")
    return {"status": "ok"}


# ---------- Papel de parede: imagens enviadas, uma lista por usuário ----------


@app.get("/api/wallpapers")
def wallpapers_list(request: Request):
    user = _require_session(request)
    return {
        "wallpapers": wallpapers.list_for(user["username"]),
        "max_bytes": wallpapers.MAX_BYTES,
        "max_items": wallpapers.MAX_PER_USER,
    }


@app.post("/api/wallpapers")
async def wallpapers_upload(request: Request, name: str = Query("", max_length=200)):
    """Recebe a imagem no corpo da requisição e para de ler assim que passa do limite."""
    user = _require_session(request)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > wallpapers.MAX_BYTES:
            break
    try:
        return await asyncio.to_thread(wallpapers.add, user["username"], name, bytes(data))
    except wallpapers.WallpaperError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@app.get("/api/wallpapers/{key}")
def wallpapers_file(key: str, request: Request):
    found = wallpapers.find(_require_session(request)["username"], key)
    if not found:
        raise HTTPException(status_code=404, detail="Imagem não encontrada.")
    path, media_type = found
    return FileResponse(path, media_type=media_type, headers={
        "Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff",
    })


@app.delete("/api/wallpapers/{key}")
def wallpapers_delete(key: str, request: Request):
    if not wallpapers.remove(_require_session(request)["username"], key):
        raise HTTPException(status_code=404, detail="Imagem não encontrada.")
    return {"status": "ok"}


# ---------- Widgets do Início: uma lista por usuário ----------
class WidgetPlace(BaseModel):
    name: str
    region: str = ""
    lat: float = Field(allow_inf_nan=False)
    lon: float = Field(allow_inf_nan=False)


class WidgetCreate(BaseModel):
    kind: Literal["weather", "notes", "container", "service", "clock", "countdown", "feed", "minecraft", "trello", "uptime-kuma", "calendar", "github", "link", "tasks", "pomodoro", "image", "alerts", "rates", "qrcode"]
    title: str = ""
    target: str = ""
    place: Optional[WidgetPlace] = None


class WidgetNote(BaseModel):
    rev: int
    title: str = ""
    text: str = ""


class WidgetSpan(BaseModel):
    span: Literal[1, 2]


class WidgetTask(BaseModel):
    id: str = Field(max_length=40)
    text: str = Field(max_length=400)
    done: bool = False


class WidgetTasks(BaseModel):
    items: list[WidgetTask] = Field(max_length=home_widgets.MAX_TASKS)


class WidgetOrder(BaseModel):
    ids: list[str] = Field(max_length=home_widgets.LIMIT)


def _widget_call(fn, *args):
    try:
        return fn(*args)
    except KeyError:
        raise HTTPException(status_code=404, detail="Este widget já foi removido.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except OSError:
        raise HTTPException(status_code=507, detail="Não foi possível gravar no servidor. Confira o espaço em disco.")


class HomeLayoutGroup(BaseModel):
    id: str = Field(max_length=40)
    name: str = Field(max_length=200)
    keys: list[str] = Field(default_factory=list, max_length=home_layout.MAX_APPS)


class HomeLayoutSave(BaseModel):
    order: list[str] = Field(default_factory=list, max_length=home_layout.MAX_APPS)
    groups: list[HomeLayoutGroup] = Field(default_factory=list, max_length=home_layout.MAX_GROUPS)


@app.get("/api/home-layout")
def home_layout_get(request: Request):
    return home_layout.read(_require_session(request)["username"])


@app.put("/api/home-layout")
def home_layout_put(req: HomeLayoutSave, request: Request):
    user = _require_session(request)["username"]
    groups = [g.model_dump() for g in req.groups]
    return _widget_call(home_layout.save, user, req.order, groups)


@app.get("/api/widgets")
def widgets_list(request: Request):
    return {"widgets": home_widgets.read(_require_session(request)["username"]), "max_items": home_widgets.LIMIT}


@app.post("/api/widgets")
def widgets_create(req: WidgetCreate, request: Request):
    user = _require_session(request)["username"]
    return _widget_call(home_widgets.add, user, req.kind, req.title, req.target, req.place and req.place.model_dump())


@app.put("/api/widgets/order")
def widgets_order(req: WidgetOrder, request: Request):
    return {"widgets": _widget_call(home_widgets.reorder, _require_session(request)["username"], req.ids)}


@app.get("/api/widgets/places")
async def widgets_places(request: Request, q: str = Query(min_length=2, max_length=100)):
    _require_session(request)
    try:
        return {"places": await weather.places(q.strip())}
    except weather.WeatherError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/weather")
async def widgets_weather(widget_id: str, request: Request):
    """A cidade vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "weather":
        raise HTTPException(status_code=404, detail="Este widget não mostra o tempo.")
    try:
        return await weather.forecast(item["place"]["lat"], item["place"]["lon"])
    except weather.WeatherError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/feed")
async def widgets_feed(widget_id: str, request: Request):
    """O endereço vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "feed":
        raise HTTPException(status_code=404, detail="Este widget não mostra um feed.")
    try:
        return await feeds.read(item["url"])
    except feeds.FeedError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/minecraft")
async def widgets_minecraft(widget_id: str, request: Request):
    """O endereço vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "minecraft":
        raise HTTPException(status_code=404, detail="Este widget não mostra um servidor Minecraft.")
    return await minecraft.status(item["target"])

@app.get("/api/widgets/{widget_id}/rates")
async def widgets_rates(widget_id: str, request: Request):
    """Cotações da PTAX (dólar, euro e libra). Não depende de nada do widget salvo."""
    _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    try:
        return await rates.latest()
    except rates.RatesError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/calendar")
async def widgets_calendar(widget_id: str, request: Request):
    """O endereço do calendário vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "calendar":
        raise HTTPException(status_code=404, detail="Este widget não mostra um calendário.")
    try:
        return await calendar_ics.read(item["url"])
    except calendar_ics.CalendarError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/uptime-kuma")
async def widgets_uptime_kuma(widget_id: str, request: Request):
    """O endereço da página vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "uptime-kuma":
        raise HTTPException(status_code=404, detail="Este widget não mostra uma página de status.")
    try:
        return await uptime_kuma.status(item["url"])
    except uptime_kuma.KumaError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/github")
async def widgets_github(widget_id: str, request: Request):
    """O repositório vem do widget salvo. O token, se houver, fica no servidor."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "github":
        raise HTTPException(status_code=404, detail="Este widget não mostra versões do GitHub.")
    try:
        return await github_release.latest(item["target"])
    except github_release.GithubError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/widgets/{widget_id}/trello")
async def widgets_trello(widget_id: str, request: Request):
    """A lista vem do widget salvo. Chave e token ficam no servidor."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "trello":
        raise HTTPException(status_code=404, detail="Este widget não mostra o Trello.")
    try:
        return await trello.cards(item["target"])
    except trello.TrelloError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@app.put("/api/widgets/{widget_id}/place")
def widgets_place(widget_id: str, req: WidgetPlace, request: Request):
    return _widget_call(home_widgets.set_place, _require_session(request)["username"], widget_id, req.model_dump())


@app.put("/api/widgets/{widget_id}/tasks")
def widgets_tasks(widget_id: str, req: WidgetTasks, request: Request):
    return _widget_call(home_widgets.set_tasks, _require_session(request)["username"], widget_id, [t.model_dump() for t in req.items])


@app.put("/api/widgets/{widget_id}/span")
def widgets_span(widget_id: str, req: WidgetSpan, request: Request):
    """Largura do widget no Início: 1 (normal) ou 2 (linha inteira)."""
    return _widget_call(home_widgets.set_span, _require_session(request)["username"], widget_id, req.span)


@app.put("/api/widgets/{widget_id}/note")
def widgets_note(widget_id: str, req: WidgetNote, request: Request):
    user = _require_session(request)["username"]
    try:
        return _widget_call(home_widgets.save_note, user, widget_id, req.rev, req.title, req.text)
    except home_widgets.NoteConflict:
        return JSONResponse({"detail": "Esta nota mudou em outro aparelho.", "code": "conflict"}, status_code=409)


@app.delete("/api/widgets/{widget_id}")
def widgets_delete(widget_id: str, request: Request):
    _widget_call(home_widgets.remove, _require_session(request)["username"], widget_id)
    return {"status": "ok"}


# ---------- Recuperação de senha ----------

class RecoverRequest(BaseModel):
    username: str


class RecoverConfirm(BaseModel):
    username: str
    code: str
    new_password: str


@app.post("/api/auth/recover/request")
def auth_recover_request(req: RecoverRequest):
    username = req.username.strip()
    code = authn.request_recovery(username)
    if code:
        text = f"Código de recuperação do VerticeLab para {username}: {code}. Vale por 15 minutos."
        delivered = any(notify.send(name, text) for name in notify.CHANNELS)
        if not delivered:
            # Sem canal ligado, o código aparece só no log do servidor (acesso à máquina).
            print(f"[recuperação] código para {username}: {code} (nenhum canal de notificação ligado)", flush=True)
        _log_activity("autenticação", f"código de recuperação gerado para {username}")
    # Resposta igual para usuário existente ou não, para não revelar contas.
    return {"status": "sent", "message": "Se a conta existir, um código foi enviado pelos canais de notificação ligados."}


@app.post("/api/auth/recover/confirm")
def auth_recover_confirm(req: RecoverConfirm, tasks: BackgroundTasks):
    try:
        authn.confirm_recovery(req.username.strip(), req.code, req.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("autenticação", f"senha redefinida para {req.username.strip()}")
    tasks.add_task(_sync_panels, req.username.strip(), req.new_password)
    return {"status": "ok"}


class ImportRequest(BaseModel):
    inspect: str = Field(max_length=5_000_000)  # saída do docker inspect da máquina antiga
    apps: list[str] = []  # só para publicar: os app_id escolhidos na tela
    accept_risks: bool = False
    parar_origem: bool = False  # para o container antigo antes de copiar (o corte)


def _import_plan(text: str) -> dict:
    try:
        return importer.plan(importer.parse(text))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/import/preview")
def import_preview(req: ImportRequest, request: Request):
    """Só lê: mostra o que seria importado, sem senhas. Não publica nem copia nada."""
    _require_admin(request)
    return importer.public_view(_import_plan(req.inspect))


class ImportSsh(BaseModel):
    host: str = Field(max_length=253)
    user: str = Field(max_length=32)
    port: int = Field(default=22, ge=1, le=65535)
    apps: list[str] = []
    accept_risks: bool = False
    parar_origem: bool = False  # para o container antigo antes de copiar (o corte)


IMPORT_KEY = Path(os.getenv("IMPORT_SSH_KEY", "/app/data/import_key"))


def _import_ssh_plan(req: ImportSsh) -> dict:
    if not IMPORT_KEY.is_file():
        raise HTTPException(status_code=400, detail="Sem chave SSH para importar: cadastre a chave em Configurações > Avançadas")
    try:
        containers = importer.read_ssh(req.host, req.user, req.port, str(IMPORT_KEY))
        return importer.plan(containers)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ImportKey(BaseModel):
    key: str = Field(max_length=16_384)  # chave privada OpenSSH; só o administrador grava


@app.get("/api/import/key")
def import_key_status(request: Request):
    """Diz só se há chave cadastrada. O conteúdo nunca volta para a tela."""
    _require_admin(request)
    return {"configured": IMPORT_KEY.is_file()}


@app.put("/api/import/key")
def import_key_save(req: ImportKey, request: Request):
    _require_admin(request)
    key = req.key.strip() + "\n"
    if not key.startswith("-----BEGIN ") or "PRIVATE KEY-----" not in key:
        raise HTTPException(status_code=400, detail="Cole a chave privada inteira (começa com -----BEGIN)")
    IMPORT_KEY.parent.mkdir(parents=True, exist_ok=True)
    tmp = IMPORT_KEY.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(key)
    os.replace(tmp, IMPORT_KEY)
    _log_activity("importar", "chave SSH de importação cadastrada")
    return {"configured": True}


@app.delete("/api/import/key")
def import_key_remove(request: Request):
    _require_admin(request)
    IMPORT_KEY.unlink(missing_ok=True)
    _log_activity("importar", "chave SSH de importação removida")
    return {"configured": False}


@app.post("/api/import/ssh/preview")
def import_ssh_preview(req: ImportSsh, request: Request):
    """Lê a máquina antiga por SSH (só leitura) e mostra o plano, sem senhas."""
    _require_admin(request)
    return importer.public_view(_import_ssh_plan(req))


@app.post("/api/import/ssh/apply")
def import_ssh_apply(req: ImportSsh, request: Request):
    """Publica os apps escolhidos, como /api/import/apply. Copie os dados antes com o roteiro."""
    _require_admin(request)
    result = _import_ssh_plan(req)
    chosen = [e for e in result["apps"] if e["status"] == "pronto" and e["app_id"] in set(req.apps)]
    if not chosen:
        raise HTTPException(status_code=400, detail="Nenhum app pronto para importar foi escolhido")
    source = f"{req.user.strip()}@{req.host.strip()}"
    key_text = IMPORT_KEY.read_text(encoding="utf-8")
    published, failed = [], []
    for entry in chosen:
        # Primeiro os dados, depois o app: o deploy só sobe com as pastas já preenchidas.
        try:
            importer.run_transfer(docker.from_env(), entry, source, req.port, key_text, req.parar_origem)
        except ValueError as exc:
            failed.append({"app": entry["app_id"], "motivo": str(exc)})
            continue
        except Exception as exc:
            failed.append({"app": entry["app_id"], "motivo": f"Não deu para copiar os dados: {exc}"})
            continue
        try:
            publish_app(PublishRequest(**entry["publish"], accept_risks=req.accept_risks), request)
            published.append(entry["app_id"])
        except HTTPException as exc:
            failed.append({"app": entry["app_id"], "motivo": exc.detail})
    _log_activity("importar", f"{len(published)} app(s) importados por SSH de outro servidor")
    return {"publicados": published, "falhas": failed}


@app.post("/api/import/apply")
def import_apply(req: ImportRequest, request: Request):
    """Publica os apps escolhidos pelo mesmo caminho da Loja. Os dados devem estar copiados antes (copy_script)."""
    _require_admin(request)
    result = _import_plan(req.inspect)
    wanted = set(req.apps)
    chosen = [e for e in result["apps"] if e["status"] == "pronto" and e["app_id"] in wanted]
    if not chosen:
        raise HTTPException(status_code=400, detail="Nenhum app pronto para importar foi escolhido")
    published, failed = [], []
    for entry in chosen:
        if entry["data"]:
            failed.append({"app": entry["app_id"], "motivo": "Tem pastas de dados: importe por SSH, para copiar os dados antes de publicar."})
            continue
        try:
            publish_app(PublishRequest(**entry["publish"], accept_risks=req.accept_risks), request)
            published.append(entry["app_id"])
        except HTTPException as exc:
            failed.append({"app": entry["app_id"], "motivo": exc.detail})
    _log_activity("importar", f"{len(published)} app(s) importados de outro servidor")
    return {"publicados": published, "falhas": failed}


@app.get("/api/apps")
def list_apps():
    """Apps conhecidos: pastas de stacks no repositório GitOps e containers rodando no Docker.

    Não inventa lista: se o repositório ainda não foi sincronizado, mostra só o que roda.
    """
    containers = _cached_sync("containers", 5, _build_containers).get("containers", [])
    running = {c["name"]: c for c in containers}
    apps: dict[str, dict] = {}

    stacks_dir = REPO_DIR / APPS_DIR
    if stacks_dir.is_dir():
        for folder in sorted(stacks_dir.iterdir()):
            if (folder / "docker-compose.yml").exists():
                apps[folder.name] = {"name": folder.name, "source": "git"}

    # Containers entram pelo próprio nome: é com ele que /api/apps/{name}/gitops acha o container.
    for c in containers:
        if c["name"] not in apps:
            apps[c["name"]] = {"name": c["name"], "source": "docker"}

    result = []
    for name, info in apps.items():
        container = running.get(name)
        result.append({
            **info,
            "running": bool(container and container["status"] == "running"),
            "image": container["image"] if container else None,
            "project": container["project"] if container else None,
        })
    return {"apps": result}


@app.get("/api/apps/{name}/gitops")
def app_gitops(name: str):
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido")
    repo_ready = (REPO_DIR / ".git").exists()
    app_exists = repo_ready and (REPO_DIR / APPS_DIR / name / "docker-compose.yml").exists()

    # Antes de ler os containers: o fim do deploy descarta a lista antiga do cache.
    deploying = DEPLOYS.is_running(name)
    # Mesmo cache de 5 s de /api/containers: listar o Docker sem cache leva ~27 s com 100+ containers.
    containers = _cached_sync("containers", 5, _build_containers).get("containers", [])
    running = next((c for c in containers if c["name"] == name), None)
    # Todos os containers do app (o projeto do Compose), com o papel de cada um para a tela agrupar.
    members = [c for c in containers if c["project"] == name]
    if running and running not in members:
        members.append(running)
    resources = sorted(
        (
            {
                "name": c["name"],
                "image": c["image"],
                "status": c["status"],
                "role": app_control.container_role(c["name"], name, c.get("service", ""), c["image"]),
            }
            for c in members
        ),
        key=lambda c: (app_control.ROLE_ORDER.index(c["role"]), c["name"]),
    )

    commits: list[dict] = []
    commits_error = ""
    if repo_ready:
        try:
            commits = _repo_commits(name)
        except HTTPException as exc:
            commits_error = exc.detail

    drift = {"state": "unknown", "reason": "", "items": []}
    if not repo_ready:
        drift["reason"] = "Repositório GitOps ainda não sincronizado. Configure GIT_REPO_URL e GITHUB_TOKEN."
    elif not app_exists:
        drift["reason"] = "Este app não tem pasta no repositório."
    elif deploying:
        drift.update(state="deploying", reason="Deploy em andamento. A comparação volta quando ele terminar.")
    elif running is None:
        drift["reason"] = "Nenhum container com este nome foi encontrado no Docker."
    else:
        try:
            images = _app_service_images(name)
        except Exception:
            images = {}
            drift["reason"] = "Não foi possível ler o docker-compose.yml do app."
        if images:
            service_image = images.get(name) or (next(iter(images.values())) if len(images) == 1 else "")
            if not service_image:
                drift["reason"] = "Serviço principal não encontrado no compose."
            else:
                want, have = _norm_image(service_image), _norm_image(running["image"])
                if want != have:
                    drift["items"].append({"field": "imagem", "git": want, "running": have})
                if running["status"] != "running":
                    drift["items"].append({"field": "estado", "git": "running", "running": running["status"]})
                drift["state"] = "drift" if drift["items"] else "ok"

    activity = HISTORY.activity(10, search=name, hide=ADMIN_ACTIVITY)
    last_deploy = next(iter(HISTORY.activity(1, search=f"publicar {name} ", action="publicar")), None)

    volumes = _app_details(name).get("volumes")
    return {
        "app": name,
        "data_warning": _data_warning(name, volumes) if running and volumes else None,
        "git": {
            "configured": bool(GIT_REPO_URL),
            "synced": repo_ready,
            "branch": GIT_BRANCH,
            "app_path": f"{APPS_DIR}/{name}",
            "app_exists": app_exists,
            "last_commit": commits[0] if commits else None,
            "error": commits_error,
        },
        "runtime": running,
        "containers": resources,
        "drift": drift,
        "timeline": {"commits": commits, "activity": activity},
        "last_deploy": last_deploy,
        "backup": app_backup.summary(name),
    }


@app.get("/api/apps/{name}/compose")
def app_compose(name: str, request: Request):
    """docker-compose.yml publicado do app, para a aba YAML. Só administrador: o arquivo traz as variáveis do app."""
    _require_admin(request)
    if not PUBLISH_ID_RE.fullmatch(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    _ensure_apps_repo()
    path = REPO_DIR / APPS_DIR / name / "docker-compose.yml"
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{name} não está no repositório de apps.")
    text = path.read_text(encoding="utf-8")
    current = app_options.read(text, name, _app_details(name).get("volumes", []), DOMAIN) or {}
    return {"app": name, "compose": text, "port": current.get("port") or 80}


@app.get("/api/apps/{name}/diagnosis")
async def app_diagnosis_view(name: str, request: Request):
    """Por que o app não responde: só lê o Docker, a porta e o Traefik. Não muda nada."""
    _require_session(request)
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    routes = (await get_traefik_routes()).get("routes", [])
    update_available = False
    try:
        update_available = any(a["app"] == name and a["available"] for a in app_update.overview()["apps"])
    except Exception:
        pass  # Sem o repositório de apps, o diagnóstico segue sem o aviso de versão.
    try:
        facts = await run_in_threadpool(lambda: app_diagnosis.gather(docker.from_env(), name, routes, update_available))
    except docker.errors.DockerException as exc:
        print(f"[diagnóstico] Docker: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")
    return app_diagnosis.diagnose(facts)


@app.get("/api/apps/{name}/options")
def app_install_options(name: str, request: Request):
    """Opções do app já publicado, para a Loja abrir o formulário como ele está hoje."""
    _require_session(request)
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    path = REPO_DIR / APPS_DIR / name / "docker-compose.yml"
    _ensure_apps_repo()
    current = app_options.read(path.read_text(encoding="utf-8"), name, _app_details(name).get("volumes", []), DOMAIN) if path.exists() else None
    return {"published": current is not None, "current": current}


@app.get("/api/apps/{name}/compose")
def app_compose_text(name: str, request: Request):
    """O docker-compose.yml publicado, antes de recriar o app. Só leitura."""
    _require_admin(request)
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    _ensure_apps_repo()
    path = REPO_DIR / APPS_DIR / name / "docker-compose.yml"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Este app não tem docker-compose.yml publicado.")
    return {"app": name, "yaml": path.read_text(encoding="utf-8")}


@app.get("/api/apps/{name}/diagnostico")
def app_diagnosis(name: str, request: Request):
    """Por que o app parou: lê o fim do log do container e diz onde mexer. Não altera nada."""
    _require_admin(request)
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    try:
        container = docker.from_env().containers.get(name)
    except docker.errors.NotFound:
        return {"status": "missing", "problemas": []}
    logs = container.logs(tail=300).decode("utf-8", "replace")
    return {"status": container.status, "problemas": app_problems.diagnose(logs, container.status)}


@app.get("/api/apps/{name}/diff")
def app_diff(name: str, commit: str = Query(..., min_length=7, max_length=40), to_apply: bool = False):
    """O que o commit mudou; com to_apply, o que mudaria no app se aquela versão fosse aplicada agora."""
    if not CONTAINER_NAME_RE.match(name) or not HASH_RE.match(commit):
        raise HTTPException(status_code=400, detail="Parâmetros inválidos")
    if not (REPO_DIR / ".git").exists():
        raise HTTPException(status_code=409, detail="Repositório GitOps ainda não sincronizado")
    if to_apply:
        args = ["diff", "HEAD", commit, "--", f"{APPS_DIR}/{name}/docker-compose.yml"]
    else:
        args = ["show", "--format=", commit, "--", f"{APPS_DIR}/{name}"]
    out = _run_git(args, cwd=REPO_DIR)
    return {"app": name, "commit": commit, "diff": out[:20000]}


PUBLISH_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")


# Uma operação por vez no clone: cada uma troca os arquivos e a posição da branch.
_repo_lock = threading.RLock()


def _sync_apps_repo() -> None:
    """Deixa REPO_DIR igual ao remoto, na branch configurada. Funciona também com remoto vazio.

    O clone é só do painel: commit local que não foi aceito pelo remoto é descartado,
    para não aparecer como app nem ir junto na próxima publicação.
    """
    if not REPO_DIR.exists():
        # Clona ao lado e só então troca o nome: quem lê nunca vê um clone pela metade.
        partial = REPO_DIR.with_name(REPO_DIR.name + ".parcial")
        shutil.rmtree(partial, ignore_errors=True)
        _run_git(["clone", _auth_repo_url(), str(partial)])
        partial.rename(REPO_DIR)
    else:
        # O token ou o repositório podem ter mudado depois do clone.
        _run_git(["remote", "set-url", "origin", _auth_repo_url()], cwd=REPO_DIR)
        _run_git(["fetch", "--prune", "origin"], cwd=REPO_DIR)
    remote_ref = f"origin/{GIT_BRANCH}"
    has_branch = subprocess.run(
        ["git", "rev-parse", "--verify", "-q", remote_ref], cwd=str(REPO_DIR), capture_output=True
    ).returncode == 0
    if has_branch:
        _run_git(["checkout", "-f", "-B", GIT_BRANCH, remote_ref], cwd=REPO_DIR)
        _run_git(["clean", "-fdq"], cwd=REPO_DIR)
    else:
        # A branch ainda não existe no remoto: cria a local, sem commits próprios anteriores.
        _run_git(["checkout", "-B", GIT_BRANCH], cwd=REPO_DIR)


CLONE_RETRY_S = 30
_clone_failure = (0.0, "")  # Última falha: quando e por quê.


def _ensure_apps_repo() -> str:
    """Baixa o repositório de apps se ele falta: o clone some quando o painel é recriado.

    Devolve o motivo quando não consegue. Depois de uma falha, espera um pouco antes de tentar de novo.
    """
    global _clone_failure
    if (REPO_DIR / ".git").exists() or not GIT_REPO_URL:
        return ""
    with _repo_lock:
        if (REPO_DIR / ".git").exists():
            return ""
        failed_at, reason = _clone_failure
        if reason and time.monotonic() - failed_at < CLONE_RETRY_S:
            return reason
        try:
            _sync_apps_repo()
        except (HTTPException, OSError) as exc:
            _clone_failure = (time.monotonic(), str(getattr(exc, "detail", exc)))
            return _clone_failure[1]
        _clone_failure = (0.0, "")
        return ""


@app.on_event("startup")
async def start_apps_repo():
    async def _watch():
        while True:
            await asyncio.to_thread(_ensure_apps_repo)
            await asyncio.sleep(CLONE_RETRY_S)

    asyncio.create_task(_watch())


def _commit(message: str) -> None:
    _run_git(["config", "user.name", GIT_USER_NAME], cwd=REPO_DIR)
    _run_git(["config", "user.email", GIT_USER_EMAIL], cwd=REPO_DIR)
    _run_git(["commit", "-m", message], cwd=REPO_DIR)


def _commit_and_push(message: str) -> None:
    """Grava o que está no índice e envia. Se o remoto recusar, desfaz tudo no clone."""
    head = subprocess.run(["git", "rev-parse", "--verify", "-q", "HEAD"], cwd=str(REPO_DIR), capture_output=True, text=True)
    try:
        _commit(message)
        _run_git(["push", "origin", GIT_BRANCH], cwd=REPO_DIR)
    except HTTPException as exc:
        if head.returncode == 0:
            _run_git(["reset", "--hard", head.stdout.strip()], cwd=REPO_DIR)
        else:
            shutil.rmtree(REPO_DIR, ignore_errors=True)  # Repositório vazio: não há para onde voltar.
        if re.search(r"40[13]|denied|not granted|Authentication failed", str(exc.detail), re.IGNORECASE):
            raise HTTPException(status_code=502, detail=f"Nada foi publicado: o repositório recusou o envio. {infra_apply.TOKEN_WRITE_HELP}")
        raise HTTPException(status_code=502, detail=f"Nada foi publicado. {exc.detail}")


def _validate_publish_request(req: PublishRequest) -> None:
    if req.options and req.options.login_mode == "panel" and not app_login.supports(req.app_id):
        raise HTTPException(status_code=400, detail="Este app não tem login que aceite a senha do VerticeLab. Escolha o login próprio.")
    # app_id vira nome de pasta (App/<app_id>) e de container: aceita só o padrão seguro.
    if not PUBLISH_ID_RE.fullmatch(req.app_id):
        raise HTTPException(status_code=400, detail="Identificador de app inválido")
    sub = (req.subdomain or req.app_id).strip().lower()
    if not PUBLISH_ID_RE.fullmatch(sub):
        raise HTTPException(status_code=400, detail="Subdomínio inválido: use letras minúsculas, números, ponto, traço ou sublinhado")
    if req.auth_mode not in ("auth", "public"):
        raise HTTPException(status_code=400, detail="Acesso inválido: use auth ou public")
    if not 1 <= req.port <= 65535:
        raise HTTPException(status_code=400, detail="Porta interna inválida")
    if not req.custom_compose and not req.image.strip():
        raise HTTPException(status_code=400, detail="Imagem Docker obrigatória")
    try:
        _data_folders(req)
        app_options.check(req.options or app_options.Options())
        if req.options and req.options.network == "host" and req.with_postgres:
            raise ValueError("Na rede do servidor o app não alcança o Postgres incluído: use só um dos dois")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def _data_root(req: PublishRequest) -> str:
    """Pasta dos dados do app. Só aceita volume que existe e pode ser escrito."""
    install = req.install_volume or ""
    data = install if req.data_volume is None else req.data_volume
    known = {v["mount"]: v for v in host_disks.install_volumes()}
    for volume in {install, data} - {"", "/"}:
        if volume not in known:
            raise HTTPException(status_code=400, detail=f"O volume {volume} não está disponível neste servidor.")
        if known[volume]["read_only"]:
            raise HTTPException(status_code=400, detail=f"O volume {volume} está só para leitura.")
    return app_data.root_for(data)


@app.get("/api/host/volumes")
def host_volumes_view(request: Request):
    _require_admin(request)
    try:
        return {"volumes": host_disks.install_volumes()}
    except OSError:
        raise HTTPException(status_code=502, detail="Não foi possível ler os volumes do servidor.")


def _data_folders(req: PublishRequest) -> list[str]:
    folders = app_data.clean(req.volumes if req.volumes is not None else _known_app(req.app_id).get("volumes", DEFAULT_VOLUMES))
    # Pasta do servidor escolhida pela pessoa ocupa o lugar da pasta de dados.
    chosen = {f.container.strip().rstrip("/") for f in req.options.host_folders} if req.options else set()
    return [f for f in folders if f not in chosen]


def _kept_mounts(req: PublishRequest) -> dict[str, str]:
    """Montagens do compose publicado que continuam. Com as opções na tela, as pastas de fora do app vêm dela."""
    current = _published_mounts(req.app_id)
    if req.options is None:
        return current
    chosen = {f.container.strip().rstrip("/") for f in req.options.host_folders}
    return {path: host for path, host in current.items() if app_data.is_own(host, req.app_id) and path not in chosen}


def _published_mounts(app_id: str) -> dict[str, str]:
    path = REPO_DIR / APPS_DIR / app_id / "docker-compose.yml"
    return app_data.service_mounts(path.read_text(encoding="utf-8"), app_id) if path.exists() else {}


def _container_exists(name: str) -> bool:
    try:
        docker.from_env().containers.get(name)
        return True
    except Exception:
        return False


def _data_warning(app_id: str, folders: list[str]) -> Optional[dict]:
    """App em uso cujos dados estão só dentro do container: recriar o container apaga tudo."""
    if not (REPO_DIR / APPS_DIR / app_id / "docker-compose.yml").exists():
        return None
    current = _published_mounts(app_id)
    missing = app_data.unsaved(folders, current)
    if not missing:
        return None
    return {"folders": missing, "commands": app_data.copy_commands(app_id, missing, current)}


def _router_labels(app_id: str) -> str:
    """Labels do roteador do app: túnel usa a porta 80; modo direto usa HTTPS com Let's Encrypt."""
    try:
        direct = _db(setupdb.get_config).get("exposure") == "direct"
    except Exception:
        direct = False
    if not direct:
        return f'      - "traefik.http.routers.{app_id}.entrypoints=web"'
    return "\n".join([
        f'      - "traefik.http.routers.{app_id}.entrypoints=websecure"',
        f'      - "traefik.http.routers.{app_id}.tls=true"',
        f'      - "traefik.http.routers.{app_id}.tls.certresolver=le"',
    ])


# Portas da própria plataforma no host.
RESERVED_HOST_PORTS = {80, 443, 8000, 9120, 51515}


def _compose_host_ports(compose: str) -> list[int]:
    """Portas publicadas no host por um docker-compose.yml, nas formas curta e longa."""
    try:
        services = (yaml.safe_load(compose) or {}).get("services") or {}
    except (yaml.YAMLError, AttributeError):
        return []
    found = []
    for service in services.values():
        for item in (service or {}).get("ports") or []:
            # Curta: [ip:]porta-do-host:porta-do-container[/protocolo].
            parts = str(item).split("/")[0].split(":")
            host = item.get("published") if isinstance(item, dict) else parts[-2] if len(parts) > 1 else ""
            if str(host or "").isdigit():
                found.append(int(host))
    return found



def _host_ports_in_use(app_id: str) -> tuple[set[int], list[int]]:
    """Portas do servidor ocupadas por outros, e as que o próprio app já publica."""
    others: set[int] = set()
    own: list[int] = []
    for file in (REPO_DIR / APPS_DIR).glob("*/docker-compose.yml"):
        ports = _compose_host_ports(file.read_text(encoding="utf-8"))
        if file.parent.name == app_id:
            own = ports
        else:
            others.update(ports)
    return RESERVED_HOST_PORTS | others | (host_net.listening_ports() - set(own)), own


def _check_host_ports(req: PublishRequest) -> None:
    """Porta escolhida pela pessoa que já tem dono: avisa antes, em vez de falhar na instalação."""
    opts = req.options
    if req.custom_compose or not opts:
        return
    used, _ = _host_ports_in_use(req.app_id)
    wanted = [p.host for p in opts.ports if p.protocol == "tcp"]
    if opts.network == "host":
        running = _container_exists(req.app_id)  # o próprio app já pode estar ouvindo nela
        wanted += [] if running else [req.port]
    elif opts.host_port and not DOMAIN:
        wanted.append(opts.host_port)
    taken = [str(p) for p in wanted if p in used]
    if taken:
        raise HTTPException(status_code=409, detail=f"A porta {', '.join(taken)} do servidor já está em uso. Escolha outra.")


def _app_host_port(req: PublishRequest) -> int:
    """Porta do host para o app quando não há domínio: a do app, se livre, ou a próxima livre."""
    used, own = _host_ports_in_use(req.app_id)
    extra = {p.host for p in req.options.ports} if req.options else set()
    if req.options and req.options.host_port:
        return req.options.host_port  # Conferida em _check_host_ports.
    if own and own[0] not in extra:
        return own[0]  # App já publicado: mantém o endereço.
    used |= extra
    # Abaixo de 1024 ficam serviços do sistema: usa 8080 em diante.
    port = req.port if req.port >= 1024 else 8080
    while port in used:
        port += 1
    if port > 65535:
        raise HTTPException(status_code=409, detail="Não há porta livre no servidor para este app.")
    return port


def _https_container_port(req: PublishRequest) -> Optional[int]:
    """Porta HTTPS do container, quando o catálogo diz que o app só abre nela (certificado próprio)."""
    app = _app_details(req.app_id)
    return app["https_port"] if app.get("https_port") and req.port == app.get("port") else None


def _direct_container_port(req: PublishRequest) -> int:
    """Porta do container para abrir por IP: a HTTPS do app, quando o catálogo diz que ele precisa dela."""
    return _https_container_port(req) or req.port


def _build_app_compose(req: PublishRequest) -> str:
    sub = (req.subdomain or req.app_id).strip().lower()
    middlewares = []
    if req.auth_mode == "auth":
        middlewares.append("authelia@docker")
    if req.rate_limit:
        middlewares.append(f"{req.app_id}-ratelimit@docker")
    mw_label = f'\n      - "traefik.http.routers.{req.app_id}.middlewares={",".join(middlewares)}"' if middlewares else ""
    router = _router_labels(req.app_id)
    rl_labels = "".join(
        f'\n      - "traefik.http.middlewares.{req.app_id}-ratelimit.{key}={value}"'
        for key, value in app_protection.rate_config("entrypoints=websecure" in router).items()
    ) if req.rate_limit else ""
    db_var = req.app_id.upper().replace("-", "_") + "_DB_PASSWORD"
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
      POSTGRES_PASSWORD: ${{{db_var}:?defina {db_var} no Komodo}}
    volumes:
      - /srv/stacks/{req.app_id}/db:/var/lib/postgresql/data
"""
        if req.with_postgres
        else ""
    )
    opts = req.options or app_options.Options()
    extra = app_options.extra_network(opts)  # rede que já existe no servidor, além da proxy
    net_block = "networks:\n  proxy:\n    external: true\n" + (f"  {extra}:\n    external: true\n" if extra else "")
    net_block += "  internal:\n    driver: bridge\n" if req.with_postgres else ""
    app_nets = "\n".join(f"      - {name}" for name in ["proxy", *([extra] if extra else []), *(["internal"] if req.with_postgres else [])])
    on_host = opts.network == "host"
    if on_host:
        expose = ""  # O app abre as portas direto no servidor; o Traefik não o alcança por nome.
    elif DOMAIN:
        # App que só abre em HTTPS na porta dele (ex.: Calibre): o Traefik fala HTTPS com ele,
        # aceitando o certificado próprio do app, que não é de uma autoridade pública.
        secure = _https_container_port(req)
        tls_labels = (
            f'\n      - "traefik.http.services.{req.app_id}.loadbalancer.server.scheme=https"'
            f'\n      - "traefik.http.serversTransports.{req.app_id}-tls.insecureSkipVerify=true"'
            f'\n      - "traefik.http.services.{req.app_id}.loadbalancer.serversTransport={req.app_id}-tls@docker"'
            if secure else ""
        )
        expose = f"""    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.{req.app_id}.rule=Host(`{sub}.{DOMAIN}`)"
{router}
      - "traefik.http.services.{req.app_id}.loadbalancer.server.port={secure or req.port}"{tls_labels}{mw_label}{rl_labels}
"""
        if opts.ports:
            expose += "    ports:\n" + app_options.port_lines(opts)
    else:
        # Sem domínio não há rota no Traefik: o app abre por http://IP:porta.
        expose = "" if req.custom_compose else f"""    ports:
      - "{_app_host_port(req)}:{_direct_container_port(req)}"
{app_options.port_lines(opts)}"""
    network = "    network_mode: host\n" if on_host else f"    networks:\n{app_nets}\n"
    folders = app_data.mounts(req.app_id, _data_folders(req), _kept_mounts(req), _data_root(req))
    volumes = "".join(f"      - {host}:{path}\n" for path, host in folders.items()) + app_options.folder_lines(opts)
    volumes_block = f"    volumes:\n{volumes}" if volumes else ""
    if req.custom_compose:
        return _fill_address(req, app_options.repair_yaml(req.custom_compose)[0])  # YAML colado com quebras de linha
    compose_content = f"""{"" if on_host else net_block + chr(10)}services:
  {req.app_id}:
    image: {req.image}
    container_name: {req.app_id}
    restart: {'"no"' if opts.restart == "no" else opts.restart}
{network}{app_options.env_lines(opts)}{volumes_block}{app_options.extra_lines(opts)}{expose}{pg_service}"""

    return _fill_address(req, compose_content)


def _fill_address(req: PublishRequest, text: str) -> str:
    """Troca {endereco} e {host} pelo endereço do app: a porta só é conhecida depois de montar o compose."""
    if not req.options or not any("{endereco}" in e.value or "{host}" in e.value for e in req.options.env):
        return text
    url = _app_url(req, text)
    if not url or "IP-DO-SERVIDOR" in url:
        raise HTTPException(status_code=400, detail="O painel não sabe o endereço do servidor. Troque {endereco} ou {host}, nas variáveis, pelo endereço em que o app vai abrir.")
    for env in req.options.env:
        if not env.secret:
            env.value = env.value.replace("{endereco}", url).replace("{host}", url.split("://", 1)[1])
    return text.replace("{endereco}", url).replace("{host}", url.split("://", 1)[1])


def _app_url(req: PublishRequest, compose: str) -> str:
    if (app_options.services(compose).get(req.app_id) or {}).get("network_mode") == "host":
        return f"http://{admin_sync.read_setting('LAN_IP') or 'IP-DO-SERVIDOR'}:{req.port}"
    if DOMAIN:
        return f"https://{(req.subdomain or req.app_id).strip().lower()}.{DOMAIN}"
    ports = _compose_host_ports(compose)
    if not ports:
        return ""
    current = app_options.read(compose, req.app_id, []) or {}
    scheme = "https" if current.get("port") and current["port"] == _app_details(req.app_id).get("https_port") else "http"
    return f"{scheme}://{admin_sync.read_setting('LAN_IP') or 'IP-DO-SERVIDOR'}:{ports[0]}"


def _image_user(compose: str) -> str:
    """Usuário que a imagem do app roda (Config.User), se a imagem já estiver no servidor. Vazio se não souber."""
    for service in app_options.services(compose).values():
        image = str(service.get("image") or "")
        if not image or "$" in image:
            continue
        try:
            return str(docker.from_env(timeout=15).images.get(image).attrs.get("Config", {}).get("User") or "")
        except Exception:
            return ""
    return ""


def _app_user(app_id: str, compose: str) -> str:
    """Usuário do app: o do catálogo, ou o que a imagem declara."""
    return _app_details(app_id).get("user", "") or _image_user(compose)


def _data_owner_warning(app_id: str, compose: str) -> str:
    """Pastas de dados com conteúdo que não pertencem ao usuário do app: ele pode não iniciar (PermissionError)."""
    user = _app_user(app_id, compose)
    numeric = re.fullmatch(r"(\d+)(?::\d+)?", user.strip())
    if not numeric:
        return ""  # nome de usuário ou nada: não dá para conferir o dono daqui
    wrong = []
    for folder in app_data.service_mounts(compose, app_id).values():
        try:
            if os.stat(folder).st_uid != int(numeric[1]) and os.listdir(folder):
                wrong.append(folder)
        except OSError:
            continue  # ainda não existe, ou não dá para ler: a criação cuida dela
    if not wrong:
        return ""
    return (f"As pastas {', '.join(wrong)} não pertencem ao usuário {user} que a imagem usa. "
            f"O app pode não iniciar. Ajuste com: sudo chown -R {user} {' '.join(wrong)}")


def _prepare_app_folders(app_id: str, compose: str) -> str:
    """Apps que não rodam como root só gravam em pastas deles. Devolve um aviso se não conseguir."""
    user = _app_user(app_id, compose)
    if not user:
        return ""
    try:
        client = docker.from_env()
        image = client.containers.get(infra_apply.UI_CONTAINER).attrs["Config"]["Image"]
        app_data.prepare(client, image, app_id, list(app_data.service_mounts(compose, app_id).values()), user)
        return ""
    except Exception as exc:
        print(f"[publicar] pastas de {app_id} sem dono ajustado: {exc}", flush=True)
        return f"Não foi possível ajustar o dono das pastas de dados. Se o app não iniciar, rode: sudo chown -R {user} {app_data.STACKS_DIR}/{app_id}"


@app.post("/api/publish/preview")
def preview_publish(req: PublishRequest):
    """Gera ou confere o docker-compose.yml sem tocar no Git nem no Komodo: a tela mostra antes de confirmar."""
    _validate_publish_request(req)
    _check_host_ports(req)
    compose = _build_app_compose(req)
    checked = _check_compose(req, compose)
    if checked["errors"]:
        return {"compose": compose, "data_warning": None, "risks": [], "images": [], "changes": [], **checked}
    client = _registry_client()
    images = compose_check.images(compose)
    with ThreadPoolExecutor(max_workers=4) as pool:
        states = list(pool.map(lambda image: compose_check.image_state(client, image), images)) if client else []
    return {
        "compose": compose,
        "data_warning": _publish_data_warning(req),
        "risks": app_options.risks(compose, req.app_id),
        "images": states,
        "changes": _publish_changes(req.app_id, compose),
        **checked,
    }


def _publish_changes(app_id: str, compose: str) -> list[str]:
    """O que muda em relação ao compose gravado no Git, para a pessoa ver antes de aplicar. App novo não tem versão anterior."""
    try:
        current = _run_git(["show", f"HEAD:{APPS_DIR}/{app_id}/docker-compose.yml"], cwd=REPO_DIR)
    except HTTPException:
        return []
    return version_notes.changes(current, compose)


def _network_exists(name: str) -> bool:
    client = _registry_client()
    if client is None:
        return True  # sem o Docker não dá para conferir; a instalação acusa se faltar
    try:
        client.networks.get(name)
        return True
    except docker.errors.NotFound:
        return False
    except docker.errors.DockerException:
        return True


@app.get("/api/host/networks")
def list_networks():
    """Redes Docker deste servidor, para escolher a rede do app. A proxy é a do Traefik e vem como padrão."""
    client = _registry_client()
    if client is None:
        raise HTTPException(status_code=503, detail="O Docker não respondeu. Não dá para listar as redes.")
    names = sorted(n.name for n in client.networks.list() if n.name not in ("none", "host"))
    return {"networks": names, "default": "proxy" if "proxy" in names else ""}


def _registry_client():
    try:
        return docker.from_env(timeout=15)
    except docker.errors.DockerException:
        return None


def _publish_data_warning(req: PublishRequest) -> Optional[dict]:
    if not _container_exists(req.app_id):
        return None
    folders = _known_app(req.app_id).get("volumes", []) if req.custom_compose else _data_folders(req)
    return _data_warning(req.app_id, folders)


def _check_compose(req: PublishRequest, compose: str) -> dict:
    """Erros e avisos do compose. No editado à mão confere também portas e pastas, que o formulário já garante."""
    checked = compose_check.check(compose, req.app_id)
    if not checked["errors"]:
        owner = _data_owner_warning(req.app_id, compose)
        if owner:
            checked["warnings"].append({"line": None, "message": owner})
    extra = app_options.extra_network(req.options) if req.options else ""
    if extra and not checked["errors"] and not _network_exists(extra):
        checked["errors"].append({"line": None, "message": f"A rede {extra} não existe neste servidor. Escolha outra na lista de redes."})
    low = compose_check.low_disk(shutil.disk_usage("/"))  # no container, "/" fica no disco das imagens do Docker
    if low:
        checked["warnings"].insert(0, {"line": None, "message": low})
    if not checked["errors"]:
        _check_variables(req, compose, checked)
    if not req.custom_compose or checked["errors"]:
        return checked
    used, _ = _host_ports_in_use(req.app_id)
    taken = [str(p) for p in _compose_host_ports(compose) if p in used]
    if taken:
        checked["errors"].append({"line": None, "message": f"A porta {', '.join(taken)} do servidor já está em uso. Escolha outra."})
    missing = app_data.unsaved(_known_app(req.app_id).get("volumes", []), app_data.service_mounts(compose, req.app_id))
    if missing:
        checked["warnings"].append({"line": None, "message": f"O app guarda dados em {', '.join(missing)}, e o arquivo não liga isso a uma pasta do servidor. Os dados somem ao recriar o container."})
    return checked


def _check_variables(req: PublishRequest, compose: str, checked: dict) -> None:
    """Variáveis sem valor: a tela pede antes, em vez de a instalação falhar no Komodo. Preenche checked["variables"]."""
    typed = app_options.secrets(req.options) if req.options else {}
    wanted = {name: needed for name, needed in compose_check.variables(compose).items() if name not in typed}
    checked["variables"] = []
    if not wanted:
        return
    known = True
    try:
        saved = komodo_setup.stack_variables(req.app_id)
    except (admin_sync.KomodoError, httpx.HTTPError, OSError, RuntimeError):
        saved, known = set(), False
    wanted = {name: needed for name, needed in wanted.items() if name not in saved}
    required = [name for name, needed in wanted.items() if needed]
    if required and not known:
        checked["warnings"].append({"line": None, "message": f"O Komodo não respondeu, e não deu para conferir se {', '.join(required)} já tem valor nele. Sem valor, a instalação falha."})
    elif required and KOMODO_SYNC_NAME:
        checked["warnings"].append({"line": None, "message": f"Cadastre {', '.join(required)} no Komodo antes de publicar. Sem valor, a instalação falha."})
        return
    elif required:
        checked["errors"].append({"line": None, "message": f"Falta o valor de {', '.join(required)}. Sem ele, a instalação falha."})
    checked["variables"] = [{"name": name, "required": needed} for name, needed in wanted.items()]


def _create_app_account(app_id: str, username: str, password: str) -> None:
    problem = app_login.create_account(app_id, username, password)
    _log_activity("login", f"{app_id}: " + (problem or "conta do administrador criada com o login do VerticeLab"))


@app.post("/api/publish")
def publish_app(req: PublishRequest, request: Request):
    _validate_publish_request(req)
    authelia_note = ""
    if DOMAIN and req.auth_mode == "auth" and not req.custom_compose and _has_authelia() is False:
        # O Authelia nunca impede a instalação: sem ele ligado, o app sai sem a proteção, com aviso.
        req.auth_mode = "public"
        authelia_note = "O Authelia não está ligado: o app foi publicado sem o login dele. Ligue o Authelia para proteger o acesso."
    if req.options and req.options.login_mode == "panel":
        actor = _confirm_admin(request, req.login_password or "")  # só o administrador digitando a senha dele entra no app
        try:
            req.options.env = [*req.options.env, *app_login.secret_env(req.app_id, req.login_password or "", actor["username"])]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if req.app_id in app_login.REGISTER_APPS:
            # Em segundo plano: o container ainda não está no ar quando o painel responde. A senha fica só na memória.
            threading.Thread(
                target=_create_app_account,
                args=(req.app_id, actor["username"], req.login_password or ""),
                daemon=True,
            ).start()
    _refuse_during_backup(req.app_id)
    with _repo_lock:
        # Antes de montar o compose: a escolha da porta olha os apps já publicados no repositório.
        _sync_apps_repo()
        warning = None if req.custom_compose and not req.options else _publish_data_warning(req)
        if warning and not req.accept_data_loss:
            raise HTTPException(
                status_code=409,
                detail=f"Os dados de {req.app_id} em {', '.join(warning['folders'])} estão só dentro do container e seriam apagados. "
                "Copie os dados antes e confirme na tela de instalação.",
            )
        _check_host_ports(req)
        compose_content = _build_app_compose(req)
        if req.options:
            problems = _check_compose(req, compose_content)["errors"]
            if problems:
                raise HTTPException(status_code=400, detail=f"Nada foi publicado. {problems[0]['message']}")
            client = None if req.accept_image else _registry_client()
            for image in compose_check.images(compose_content) if client else []:
                if compose_check.image_state(client, image)["state"] == "missing":
                    raise HTTPException(status_code=409, detail=f"Nada foi publicado. A imagem {image} não foi encontrada no registro. Confira o nome na documentação do app.")
        risks = app_options.risks(compose_content, req.app_id)
        if risks:
            _require_admin(request)
            if req.options and not req.accept_risks:
                raise HTTPException(status_code=409, detail=f"Confirme o acesso ao servidor antes de publicar. {' '.join(risks)}")
        secrets = app_options.secrets(req.options) if req.options else {}
        if secrets and KOMODO_SYNC_NAME:
            names = ", ".join(secrets)
            raise HTTPException(status_code=409, detail=f"Este painel usa um Resource Sync do Komodo, que apagaria a senha. Cadastre {names} no Komodo e deixe o valor em branco aqui.")
        url = _app_url(req, compose_content)

        app_dir, before = REPO_DIR / APPS_DIR / req.app_id, _published_compose(req.app_id)
        app_dir.mkdir(parents=True, exist_ok=True)
        (app_dir / "docker-compose.yml").write_text(compose_content, encoding="utf-8")
        env_content = app_options.env_example(req.options) if req.options else req.env_vars or req.env_example
        if env_content is not None and (env_content or (app_dir / ".env.example").exists()):
            (app_dir / ".env.example").write_text(env_content, encoding="utf-8")

        _run_git(["add", f"{APPS_DIR}/{req.app_id}/"], cwd=REPO_DIR)
        # Sem mudança no Git, ainda pede o deploy: é como repetir uma publicação que o Komodo recusou.
        if _run_git(["status", "--porcelain"], cwd=REPO_DIR):
            _commit_and_push(_version_message(f"feat(app): publica {req.app_id} via VerticeLab", req.app_id, _require_session(request)["username"],
                                              "Loja", before, compose_content))
    _log_activity("publicar", f"{req.app_id} enviado ao Git e ao Komodo")

    folder_warning = "" if req.custom_compose and not req.options else _prepare_app_folders(req.app_id, compose_content)
    with DEPLOYS.preparing(req.app_id):
        komodo_warnings, update_id = _komodo_sync_and_deploy(req.app_id, secrets, req.server)

    webhook = os.getenv("WEBHOOK_URL", "").strip()
    if webhook:
        try:
            httpx.post(webhook, json={"content": f"🚀 VerticeLab: App `{req.app_id}` publicada{f" em {url}" if url else ""}"}, timeout=2.0)
        except Exception:
            pass

    if komodo_warnings:
        msg = f"App {req.app_id} enviada para o Git, mas o Komodo não confirmou o deploy: " + "; ".join(komodo_warnings)
    else:
        msg = f"App {req.app_id} enviada para o Git e enviada ao Komodo para deploy"
    if not DOMAIN and req.auth_mode == "auth":
        msg += ". Sem domínio, o app abre direto pela porta"
    if folder_warning:
        msg += f". {folder_warning}"
    if authelia_note:
        msg = f"{msg}. {authelia_note}"
    return {"status": "published", "folder_warning": folder_warning, "message": msg, "url": url, "komodo_warnings": komodo_warnings, "update_id": update_id, "aviso": authelia_note}


# ---------- Versões imutáveis dos apps (Git) ----------
# Cada versão é um conteúdo do docker-compose.yml do app, guardado num commit.
# Nada é editado no lugar: aplicar uma versão cria um commit novo com aquele conteúdo.
# Voltar e avançar só movem o ponteiro entre versões distintas do histórico.
APP_SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def _app_versions(name: str) -> list[dict]:
    """Versões distintas do compose do app (só publicações), da mais nova para a mais antiga."""
    path = f"{APPS_DIR}/{name}/docker-compose.yml"
    raw = _run_git(["log", "--format=%H%x1f%cI%x1f%s%x1f%an%x1f%b%x1f.%x1e", "--", path], cwd=REPO_DIR)
    versions: list[dict] = []
    last_blob = None
    # O ponto fecha cada registro: o strip do _run_git apagaria um separador no fim.
    for record in filter(None, (r.strip("\n") for r in raw.split("\x1e"))):
        sha, when, subject, author, body, _ = record.split("\x1f")
        if " aplica versão " in subject:
            continue  # commits de aplicação repetem versões antigas: a navegação usa só as publicações
        try:
            blob = _run_git(["rev-parse", f"{sha}:{path}"], cwd=REPO_DIR)
        except HTTPException:
            continue  # commit que removeu o arquivo
        if blob == last_blob:
            continue
        last_blob = blob
        versions.append({"sha": sha, "at": when, "subject": subject, "blob": blob, "author": author, "body": body})
    return versions


def _running_refs(name: str) -> dict[str, str]:
    """{serviço: imagem com digest} do que está instalado agora. Vazio se não há nada ou o Docker não responde."""
    try:
        return app_backup.running_images(name, docker.from_env().api.containers(all=True))
    except Exception:
        return {}


def _with_digests(images: dict[str, str]) -> dict[str, str]:
    """Junta o digest que cada tag tem agora no registro. Sem resposta, fica só a tag."""
    found = {}
    with registry.Registry(timeout=6) as reg:
        for service, ref in images.items():
            try:
                found[service] = ref if "@" in ref or "$" in ref else f"{ref}@{reg.digest(ref)}"
            except Exception:
                found[service] = ref
    return found


def _version_message(subject: str, name: str, actor: str, origin: str, before: str, after: str) -> str:
    return version_notes.message(subject, actor, origin, _running_refs(name), _with_digests(version_notes.images(after)),
                                 version_notes.changes(before, after) if before else [])


def _published_compose(name: str) -> str:
    path = REPO_DIR / APPS_DIR / name / "docker-compose.yml"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _version_detail(name: str, version: dict, older: Optional[dict]) -> dict:
    """Quem, de onde, imagens e o que mudou desde a versão anterior. O commit completa o que o arquivo não diz."""
    def compose(v: dict) -> str:
        return _run_git(["show", f"{v['sha']}:{APPS_DIR}/{name}/docker-compose.yml"], cwd=REPO_DIR)

    notes, text = version_notes.parse(version["body"]), compose(version)
    recorded = dict(item.partition(": ")[::2] for item in notes["entering"])
    subject = version["subject"]
    origin = notes["origin"] or ("Loja" if " publica " in subject else "Atualização" if " atualiza " in subject
                                 else "Painel" if version["author"] == GIT_USER_NAME else "Git")
    return {
        "by": notes["by"] or version["author"], "origin": origin,
        "images": [{"service": s, "image": ref, "digest": recorded.get(s, ref).partition("@")[2]}
                   for s, ref in version_notes.images(text).items()],
        "installed": notes["installed"],
        "changes": version_notes.changes(compose(older), text) if older else [],
    }


def _app_position(name: str, versions: list[dict]) -> tuple[int, bool]:
    """(índice da versão que está no HEAD, se o compose é igual ao dela).

    Restaurar um backup com a versão fixa a imagem daquela data: o compose não é igual ao de nenhuma versão,
    e o commit diz de qual ele veio."""
    path = f"{APPS_DIR}/{name}/docker-compose.yml"
    head = _run_git(["rev-parse", f"HEAD:{path}"], cwd=REPO_DIR)
    for i, version in enumerate(versions):
        if version["blob"] == head:
            return i, True
    subject, seen = _run_git(["log", "-1", "--format=%s", "--", path], cwd=REPO_DIR), set()
    # Desfazer uma atualização aplica de novo o commit de uma restauração: segue até a versão publicada.
    while (applied := re.search(r" aplica versão ([0-9a-f]{7})", subject)) and applied[1] not in seen:
        seen.add(applied[1])
        for i, version in enumerate(versions):
            if version["sha"].startswith(applied[1]):
                return i, False
        try:
            subject = _run_git(["log", "-1", "--format=%s", applied[1]], cwd=REPO_DIR)
        except HTTPException:
            break
    return 0, False


def _version_risk(name: str, sha: str, in_use: bool) -> Optional[dict]:
    volumes = _app_details(name).get("volumes")
    if not volumes:
        return None
    compose = _run_git(["show", f"{sha}:{APPS_DIR}/{name}/docker-compose.yml"], cwd=REPO_DIR)
    return app_data.version_risk(volumes, _published_mounts(name), app_data.service_mounts(compose, name), in_use)


def _app_repo_ready(name: str) -> None:
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    reason = _ensure_apps_repo()
    if reason:
        raise HTTPException(status_code=502, detail=f"Não foi possível baixar o repositório de apps. {reason}")
    if not (REPO_DIR / ".git").exists():
        raise HTTPException(status_code=409, detail="Repositório de apps ainda não configurado.")


@app.get("/api/apps/{name}/versions")
def app_versions(name: str, request: Request):
    _require_session(request)
    _app_repo_ready(name)
    versions = _app_versions(name)
    if not versions:
        raise HTTPException(status_code=404, detail="App sem histórico no Git.")
    pos, exact = _app_position(name, versions)
    in_use = _container_exists(name)
    return {
        "versions": [
            {"sha": v["sha"], "at": v["at"], "subject": v["subject"], "current": exact and i == pos,
             "pinned": not exact and i == pos,  # no ar, mas com a imagem fixa: aplicar de novo volta à tag
             "data_risk": _version_risk(name, v["sha"], in_use),
             **_version_detail(name, v, versions[i + 1] if i + 1 < len(versions) else None)}
            for i, v in enumerate(versions)
        ],
        "running": [{"service": s, "image": ref.partition("@")[0], "digest": ref.partition("@")[2]} for s, ref in _running_refs(name).items()],
        "can_back": pos + 1 < len(versions),
        "can_forward": pos > 0,
    }


class ApplyVersionRequest(BaseModel):
    accept_data_loss: bool = False


def _check_data_risk(name: str, sha: str, accept_data_loss: bool) -> None:
    risk = None if accept_data_loss else _version_risk(name, sha, _container_exists(name))
    if risk and risk["lost"]:
        raise HTTPException(
            status_code=409,
            detail=f"Os dados de {name} em {', '.join(risk['lost'])} estão só dentro do container e seriam apagados. "
            "Copie os dados antes e confirme a troca.",
        )
    if risk:
        raise HTTPException(
            status_code=409,
            detail=f"Essa versão não usa a pasta do servidor para {', '.join(risk['hidden'])}: {name} abriria sem os dados. Confirme a troca.",
        )


def _apply_app_version(name: str, sha: str, actor: str, accept_data_loss: bool, verb: str = "foi trocado para",
                       pins: Optional[dict[str, str]] = None) -> dict:
    """pins troca a tag de cada serviço pela imagem exata, quando é a mesma tag: latest daquela data já não é a de hoje."""
    _check_data_risk(name, sha, accept_data_loss)
    path = f"{APPS_DIR}/{name}/docker-compose.yml"
    content = _run_git(["show", f"{sha}:{path}"], cwd=REPO_DIR)
    if pins:
        images = compose_images.read(content)
        same = {s: ref for s, ref in pins.items() if s in images and image_ref.same_tag(images[s], ref)}
        try:
            content = compose_images.replace(content, same)
        except (ValueError, yaml.YAMLError):
            pass  # Sem como fixar a imagem, vale a tag que está no Git.
    before = _published_compose(name)
    (REPO_DIR / path).write_text(content + "\n", encoding="utf-8")
    _run_git(["add", path], cwd=REPO_DIR)
    if not _run_git(["status", "--porcelain", "--", path], cwd=REPO_DIR):
        return {"status": "unchanged", "message": f"{name} já está nessa versão."}
    _commit_and_push(_version_message(f"feat(app): {name} aplica versão {sha[:7]} ({actor})", name, actor, "Troca de versão", before, content))
    _log_activity("app", f"{name} aplicou a versão {sha[:7]}")
    warnings, update_id = _komodo_sync_and_deploy(name)
    if warnings:
        return {"status": "committed", "message": f"Versão {sha[:7]} enviada ao Git, mas o Komodo não confirmou: " + "; ".join(warnings)}
    return {"status": "ok", "message": f"{name} {verb} a versão {sha[:7]}, enviada ao Komodo.", "update_id": update_id}


@app.post("/api/apps/{name}/versions/{sha}/apply")
def app_apply_version(name: str, sha: str, request: Request, req: ApplyVersionRequest = ApplyVersionRequest()):
    actor = _require_admin(request)
    _app_repo_ready(name)
    _refuse_during_backup(name)
    if not APP_SHA_RE.match(sha):
        raise HTTPException(status_code=400, detail="Versão inválida.")
    with DEPLOYS.preparing(name), _repo_lock:
        _sync_apps_repo()
        if sha not in {v["sha"] for v in _app_versions(name)}:
            raise HTTPException(status_code=404, detail="Essa versão não está no histórico deste app.")
        return _apply_app_version(name, sha, actor["username"], req.accept_data_loss)


@app.post("/api/apps/{name}/redeploy")
def app_redeploy(name: str, request: Request, req: ApplyVersionRequest = ApplyVersionRequest()):
    """Pede de novo o deploy do que já está no Git: desfaz o drift ou repete um deploy que falhou. Não cria commit."""
    _require_admin(request)
    _app_repo_ready(name)
    _refuse_during_backup(name)
    with DEPLOYS.preparing(name), _repo_lock:
        _sync_apps_repo()
        if not (REPO_DIR / APPS_DIR / name / "docker-compose.yml").exists():
            raise HTTPException(status_code=404, detail="Este app não está no repositório de apps.")
        _check_data_risk(name, "HEAD", req.accept_data_loss)
        # Recriar também confere o dono das pastas de dados: é o que corrige o app que não consegue gravar.
        folder_warning = _prepare_app_folders(name, (REPO_DIR / APPS_DIR / name / "docker-compose.yml").read_text(encoding="utf-8"))
        warnings, update_id = _komodo_sync_and_deploy(name)
    if warnings:
        raise HTTPException(status_code=502, detail="O Komodo não aceitou o pedido: " + "; ".join(warnings))
    _log_activity("app", f"{name} reaplicado a partir do Git")
    message = f"{name} enviado ao Komodo." + (f" {folder_warning}" if folder_warning else "")
    return {"status": "ok", "message": message, "update_id": update_id}


@app.post("/api/apps/{name}/drift/save")
def app_drift_save(name: str, request: Request):
    """Grava o drift atual num branch feature/ com marca de atenção. Não mexe no branch principal nem apaga nada."""
    actor = _require_admin(request)
    _app_repo_ready(name)
    _refuse_during_backup(name)
    with DEPLOYS.preparing(name), _repo_lock:
        _sync_apps_repo()
        if not (REPO_DIR / APPS_DIR / name / "docker-compose.yml").exists():
            raise HTTPException(status_code=404, detail="Este app não está no repositório de apps.")
        drift = app_gitops(name)["drift"]
        if drift.get("state") != "drift":
            raise HTTPException(status_code=409, detail="Não há drift neste app para salvar.")
        branch = f"feature/drift-{name}-{time.strftime('%Y%m%d-%H%M%S')}"
        note = REPO_DIR / APPS_DIR / name / "ATENCAO-DRIFT.md"
        lines = [
            f"# ATENÇÃO: drift de {name}",
            "",
            f"Salvo em {time.strftime('%Y-%m-%d %H:%M:%S')} por {actor['username']}.",
            "Este branch não é o principal: o estado abaixo foi visto no container e não foi aplicado.",
            "",
            "Diferenças entre o Git e o container:",
        ]
        lines += [f"- {it['field']}: Git {it['git']}, container {it['running']}" for it in drift.get("items", [])]
        note.write_text("\n".join(lines) + "\n", encoding="utf-8")
        try:
            _run_git(["checkout", "-B", branch], cwd=REPO_DIR)
            _run_git(["add", str(note.relative_to(REPO_DIR))], cwd=REPO_DIR)
            _commit(f"[ATENÇÃO] Drift de {name}: estado atual salvo para revisão")
            _run_git(["push", "-u", "origin", branch], cwd=REPO_DIR)
        except HTTPException as exc:
            raise HTTPException(status_code=502, detail=f"Não foi possível enviar o branch. {exc.detail}")
        finally:
            subprocess.run(["git", "checkout", "-f", GIT_BRANCH], cwd=str(REPO_DIR), capture_output=True)
    _log_activity("app", f"{name}: drift salvo em {branch} com atenção")
    return {"status": "ok", "branch": branch, "message": f"Estado salvo em {branch}, com marca de atenção. O branch principal não mudou."}


@app.post("/api/apps/{name}/history/{direction}")
def app_history_move(name: str, direction: str, request: Request, req: ApplyVersionRequest = ApplyVersionRequest()):
    """Voltar (versão mais antiga) ou avançar (mais nova) no histórico, aplicando a versão alvo."""
    actor = _require_admin(request)
    if direction not in ("back", "forward"):
        raise HTTPException(status_code=400, detail="Use back ou forward.")
    _app_repo_ready(name)
    _refuse_during_backup(name)
    with DEPLOYS.preparing(name), _repo_lock:
        _sync_apps_repo()
        versions = _app_versions(name)
        pos, _ = _app_position(name, versions)
        target = pos + 1 if direction == "back" else pos - 1
        if target < 0 or target >= len(versions):
            raise HTTPException(status_code=409, detail="Não há versão para este lado.")
        return _apply_app_version(name, versions[target]["sha"], actor["username"], req.accept_data_loss,
                                  "voltou para" if direction == "back" else "avançou para")


def _app_name(name: str) -> str:
    """App dono do container. Só consulta o Docker quando há operação de backup."""
    if app_backup.status()["job"]:
        try:
            return app_backup.resolve(name)
        except (LookupError, docker.errors.DockerException):
            pass
    return name


def _refuse_during_backup(name: str) -> None:
    if app_backup.is_busy(_app_name(name)):
        raise HTTPException(status_code=409, detail=f"Há um backup ou uma restauração de {name} em andamento. Espere terminar.")


def _git_version(app: str) -> str:
    """Commit da versão do app que está no Git, para o backup lembrar com qual versão foi feito."""
    try:
        with _repo_lock:
            if not (REPO_DIR / APPS_DIR / app / "docker-compose.yml").exists():
                return ""
            versions = _app_versions(app)
            return versions[_app_position(app, versions)[0]]["sha"] if versions else ""
    except (HTTPException, OSError):
        return ""


def _wait_deploy(update_id: str, seconds: float = 900) -> str:
    """Espera o deploy no Komodo. Devolve o motivo da falha, ou vazio."""
    deadline, retried = time.monotonic() + seconds, False
    while time.monotonic() < deadline:
        try:
            update = _komodo_call_sync("read", "GetUpdate", {"id": update_id})
        except HTTPException:
            update = {}  # Uma consulta perdida não quer dizer que falhou.
        if update.get("status") == "Complete":
            if not retried and komodo_setup.interrupted_by_prune(update):
                retried = True
                again = _komodo_call_sync("execute", "DeployStack", {"stack": update["target"]["id"]})
                update_id = (again.get("_id") or {}).get("$oid") or update_id
                continue
            _invalidate("containers")
            return "" if update.get("success") else komodo_setup.failure_reason(update)
        time.sleep(3)
    return "o Komodo não terminou o deploy a tempo"


def _version_of_backup(app: str, backup: dict, actor: str) -> str:
    """Põe no ar a versão do app que estava no Git na data do backup."""
    sha = backup["info"].get("version") or ""
    try:
        with DEPLOYS.preparing(app), _repo_lock:
            _sync_apps_repo()
            if sha not in {v["sha"] for v in _app_versions(app)}:
                return "a versão do app da data do backup não está mais no Git"
            result = _apply_app_version(app, sha, actor, True, "voltou para", backup["info"].get("images"))
    except HTTPException as exc:
        return f"os dados voltaram, mas a versão do app não: {exc.detail}"
    if result["status"] == "committed":
        return result["message"]
    problem = _wait_deploy(result["update_id"]) if result.get("update_id") else ""
    return f"os dados voltaram, mas a versão do app não: {problem}" if problem else ""


app.include_router(backup_api.router(_require_admin, _confirm_admin, _version_of_backup))
app.include_router(files_api.router(_require_admin, _confirm_admin))


class _AppsGit:
    """Repositório de apps e Komodo, como o app_update precisa deles. Ver app_update.Git."""

    def images(self) -> dict[str, dict[str, str]]:
        _ensure_apps_repo()  # O clone fica no container e some quando o painel é recriado.
        found = {}
        for path in sorted((REPO_DIR / APPS_DIR).glob("*/docker-compose.yml")):
            try:
                found[path.parent.name] = compose_images.read(path.read_text(encoding="utf-8"))
            except (OSError, ValueError, AttributeError, yaml.YAMLError):
                continue  # Compose quebrado aparece na tela do app; aqui só não há o que comparar.
        return found

    def publish(self, app: str, old: dict[str, str], new: dict[str, str], actor: str, ready) -> tuple[str, str]:
        path = REPO_DIR / APPS_DIR / app / "docker-compose.yml"
        relative = f"{APPS_DIR}/{app}/docker-compose.yml"
        with DEPLOYS.preparing(app), _repo_lock:
            try:
                _sync_apps_repo()
                text = path.read_text(encoding="utf-8").strip() + "\n"
                images = compose_images.read(text)
                if any(s not in images or not image_ref.same_tag(images[s], ref) for s, ref in old.items()):
                    raise app_update.UpdateError("o compose do app mudou no Git durante a atualização")
                pinned = compose_images.replace(text, old)
                changed = compose_images.replace(pinned, new)
                # Primeiro a versão em uso com a imagem exata: é para ela que voltar aponta.
                path.write_text(pinned, encoding="utf-8")
                _run_git(["add", relative], cwd=REPO_DIR)
                if _run_git(["status", "--porcelain", "--", relative], cwd=REPO_DIR):
                    _commit(f"feat(app): {app} fixa a versão em uso ({actor})")
                ready(_run_git(["rev-parse", "HEAD"], cwd=REPO_DIR).strip())
                path.write_text(changed, encoding="utf-8")
                _run_git(["add", relative], cwd=REPO_DIR)
                summary = ", ".join(f"{image_ref.parse(r)['name'].rsplit('/', 1)[-1]} {image_ref.parse(r)['tag']}" for r in new.values())
                _commit_and_push(_version_message(f"feat(app): {app} atualiza {summary} ({actor})", app, actor, "Atualização", pinned, changed))
            except HTTPException as exc:
                raise app_update.UpdateError(str(exc.detail)) from exc
            except (ValueError, OSError, yaml.YAMLError) as exc:
                raise app_update.UpdateError(str(exc)) from exc
            try:
                warnings, update_id = _komodo_sync_and_deploy(app)
            except HTTPException as exc:
                warnings, update_id = [str(exc.detail)], ""
        if warnings or not update_id:
            return "", "o Komodo não aceitou o deploy" + (f": {'; '.join(warnings)}" if warnings else "")
        return update_id, ""

    def go_back(self, app: str, commit: str, actor: str) -> str:
        try:
            with DEPLOYS.preparing(app), _repo_lock:
                _sync_apps_repo()
                result = _apply_app_version(app, commit, actor, True, "voltou para")
                if result["status"] == "unchanged":  # Um painel interrompido já tinha voltado o Git.
                    warnings, update_id = _komodo_sync_and_deploy(app)
                    result = {"status": "committed", "message": "; ".join(warnings)} if warnings else {"status": "ok", "update_id": update_id}
        except HTTPException as exc:
            return str(exc.detail)
        if result["status"] == "committed" or not result.get("update_id"):
            return result.get("message") or "o Komodo não aceitou o deploy"
        return _wait_deploy(result["update_id"])

    def wait(self, update_id: str) -> str:
        return _wait_deploy(update_id)

    def answers(self, app: str) -> bool:
        """Algum endereço do app responde sem erro do servidor. Pedir login (401) conta como resposta."""
        urls = [c["url"] for c in _build_containers().get("containers", []) if c["project"] == app and c["url"]]
        for url in urls:
            try:
                # Só para saber se responde: certificado próprio do app não é problema.
                if httpx.get(url, timeout=5, verify=False).status_code < 500:
                    return True
            except httpx.HTTPError:
                continue
        return False


app.include_router(update_api.router(_require_admin, _refuse_during_backup))
app.include_router(cloudflare_api.router(
    _require_admin, lambda: _db(setupdb.get_config), lambda values: _db(setupdb.set_config, values), lambda: DOMAIN, _log_activity,
))


@app.on_event("startup")
def start_app_backups():
    app_update.start(_AppsGit(), _log_activity)
    app_backup.start(_log_activity, DEPLOYS.is_running, _git_version)
    panel_update.start()


class ServerCreate(BaseModel):
    name: str
    address: str  # https://IP-ou-domínio:8120 do periphery do outro servidor


# Servidores do Komodo: só administrador (rota fora de app/access.py fica fechada para o usuário comum).
@app.get("/api/servidores")
def list_servers_route():
    try:
        return {"servers": komodo_setup.list_servers()}
    except (admin_sync.KomodoError, httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc) or "Komodo indisponível")


@app.get("/api/servidores/containers")
def remote_containers_route():
    # Só leitura, pelo Komodo. Os containers deste host vêm de /api/containers.
    try:
        return {"containers": komodo_setup.list_remote_containers()}
    except (admin_sync.KomodoError, httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc) or "Komodo indisponível")


@app.post("/api/servidores")
def add_server_route(req: ServerCreate):
    try:
        server_id = komodo_setup.add_server(req.name, req.address)
    except admin_sync.KomodoError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc) or "Komodo indisponível")
    _log_activity("servidor", f"{req.name} cadastrado")
    return {"id": server_id}


@app.delete("/api/servidores/{server_ref}")
def remove_server_route(server_ref: str):
    try:
        komodo_setup.remove_server(server_ref)
    except admin_sync.KomodoError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except (httpx.HTTPError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail=str(exc) or "Komodo indisponível")
    _log_activity("servidor", f"{server_ref} removido do Komodo")
    return {"ok": True}


class RemoveAppRequest(BaseModel):
    delete_data: bool = False  # apaga também /srv/stacks/<app>
    confirm: str = ""  # nome do app, exigido para apagar os dados


@app.delete("/api/apps/{name}")
def remove_app(name: str, req: RemoveAppRequest, request: Request):
    """Para o app, apaga o Stack no Komodo e a pasta dele no Git. Os dados ficam, salvo pedido explícito.

    A ordem permite repetir: o app só sai do Git depois de parar, e os dados são os últimos.
    """
    actor = _require_admin(request)
    if not PUBLISH_ID_RE.fullmatch(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    _refuse_during_backup(name)
    if req.delete_data:
        if req.confirm != name:
            raise HTTPException(status_code=400, detail="Digite o nome do app para apagar os dados.")
        try:
            app_removal.data_dir(name)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
    with _repo_lock:
        _sync_apps_repo()
        if not (REPO_DIR / APPS_DIR / name / "docker-compose.yml").exists():
            raise HTTPException(status_code=404, detail=f"{name} não está no repositório GitOps.")
        # Confere antes de parar o app: sem escrita no Git, a remoção ficaria pela metade.
        if GIT_REPO_URL.startswith("https://") and infra_apply.can_push(GIT_REPO_URL, GITHUB_TOKEN) is False:
            raise HTTPException(status_code=502, detail=f"{name} não foi removido. {infra_apply.TOKEN_WRITE_HELP}")
        try:
            volumes = app_removal.app_volumes(name) if req.delete_data else set()
            of_app = {"label": f"com.docker.compose.project={name}"}
            had_containers = bool(docker.from_env().containers.list(all=True, filters=of_app))
            komodo_setup.remove_stack(name)
            left = docker.from_env().containers.list(filters=of_app)
        except (admin_sync.KomodoError, httpx.HTTPError, OSError, RuntimeError, docker.errors.DockerException) as exc:
            raise HTTPException(status_code=502, detail=f"{name} não foi removido: {exc or type(exc).__name__}.")
        if left:
            names = ", ".join(c.name for c in left)
            raise HTTPException(status_code=409, detail=f"{name} não foi removido: o Komodo não controla {names}. Pare antes em Operação.")
        lost = _data_warning(name, _app_details(name).get("volumes", []))
        _run_git(["rm", "-r", "-q", "--", f"{APPS_DIR}/{name}"], cwd=REPO_DIR)
        try:
            _commit_and_push(f"feat(app): remove {name} ({actor['username']})")
        except HTTPException as exc:
            raise HTTPException(status_code=502, detail=f"{name} parou, mas continua no Git. Tente remover de novo. {exc.detail}")
    for key in ("containers", "routes", "komodo_stacks"):
        _invalidate(key)
    _log_activity("remover", f"{name} removido do Komodo e do Git")
    if not req.delete_data:
        # O .env do Komodo pode ter senhas, então sai mesmo quando os dados ficam.
        try:
            kept = app_removal.clean_stack_dir(name)
        except (RuntimeError, OSError, ValueError, docker.errors.DockerException) as exc:
            return {"status": "partial", "message": f"{name} removido, mas o compose e as variáveis dele continuam no servidor: {exc}. Apague {app_removal.STACKS_ROOT}/stacks/{name}."}
    if not req.delete_data and lost and had_containers:
        return {"status": "ok", "message": f"{name} removido. O que ele guardava em {', '.join(lost['folders'])} estava só no container e foi junto."}
    if not req.delete_data:
        where = f" Os dados continuam em {' e '.join(kept)}." if kept else ""
        return {"status": "ok", "message": f"{name} removido.{where}"}
    try:
        app_removal.delete_data(name, volumes)
    except (RuntimeError, OSError, docker.errors.DockerException) as exc:
        return {"status": "partial", "message": f"{name} removido, mas os dados não foram apagados: {exc}. Apague {app_removal.STACKS_ROOT}/{name} no servidor."}
    _log_activity("remover", f"dados de {name} apagados")
    return {"status": "ok", "message": f"{name} e os dados dele foram removidos."}


# ---------- v2.9: SMART de discos ----------
@app.get("/api/disks/smart")
def disks_smart():
    # Mudanças gravadas de cada disco: um veredito que piorou e voltou ao normal continua visível.
    result, log = host_disks.smart(), HISTORY.smart_log()
    return {**result, "disks": [
        {**d, "changes": [{"time": history.iso(e["ts"]), "text": e["text"], "worse": bool(e["worse"])}
                          for e in log if e["disk"] == alerts.disk_id(d)][:10]}
        for d in result["disks"]
    ]}


class SmartTestRequest(BaseModel):
    kind: str = "short"


@app.post("/api/disks/{name}/smart-test")
def disk_smart_test(name: str, body: SmartTestRequest, request: Request):
    actor = _require_admin(request)
    try:
        host_disks.start_test(name, body.kind)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except Exception as exc:
        print(f"[discos] teste em {name} falhou: {type(exc).__name__}: {exc}", flush=True)
        raise HTTPException(status_code=500, detail="Não foi possível iniciar o teste SMART.")
    _log_activity("discos", f"teste SMART {body.kind} iniciado em {name} por {actor['username']}")
    return {"status": "ok", "message": f"Teste iniciado em {name}."}


# ---------- v2.9: middleware Traefik por rota (GitOps) ----------
APP_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
CONTAINER_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$")


def _patch_app(app_id: str, change, state_label: str, commit_msg: str, deploy: bool = False) -> dict:
    """change recebe as labels do serviço com a rota do app e se o acesso é direto, e devolve as novas."""
    if not APP_NAME_RE.match(app_id):
        raise HTTPException(status_code=400, detail="Nome de app inválido")
    _refuse_during_backup(app_id)
    warnings, update_id = [], ""
    with DEPLOYS.preparing(app_id) if deploy else contextlib.nullcontext(), _repo_lock:
        _sync_apps_repo()
        compose_path = REPO_DIR / APPS_DIR / app_id / "docker-compose.yml"
        if not compose_path.exists():
            raise HTTPException(status_code=404, detail=f"App {app_id} não existe no repositório GitOps")
        doc = yaml.safe_load(compose_path.read_text(encoding="utf-8")) or {}
        target = app_protection.routed_service(doc, app_id)
        if target is None:
            raise HTTPException(status_code=409, detail=f"{app_id} não tem rota com domínio, ou as labels dele não estão em lista.")
        before = [str(x) for x in target["labels"]]
        after = change(target["labels"], app_protection.is_direct(target["labels"], app_id))
        if sorted(before) == sorted(str(x) for x in after):
            return {"status": "unchanged", "message": f"Nada mudou em {app_id}."}
        target["labels"] = after
        compose_path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
        _run_git(["add", f"{APPS_DIR}/{app_id}/"], cwd=REPO_DIR)
        _commit_and_push(commit_msg)
        _invalidate("routes")
        _log_activity("traefik", f"{state_label} em {app_id}")
        if deploy:
            warnings, update_id = _komodo_sync_and_deploy(app_id)
    if warnings:
        return {"status": "committed", "message": "A mudança foi para o Git, mas o Komodo não confirmou: " + "; ".join(warnings)}
    if deploy:
        return {"status": "ok", "message": f"{state_label} em {app_id}, enviado ao Komodo.", "update_id": update_id}
    return {"status": "published", "message": f"{state_label} em {app_id}. Será aplicado no próximo deploy do Komodo."}


def _geo_codes(countries: str) -> list[str]:
    try:
        return app_protection.countries_of(countries)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class ProtectionRequest(BaseModel):
    ratelimit: bool = False
    geoblock: bool = False
    countries: str = ""
    accept_data_loss: bool = False


@app.get("/api/apps/{app_id}/protection")
def app_protection_state(app_id: str):
    _app_repo_ready(app_id)
    path = REPO_DIR / APPS_DIR / app_id / "docker-compose.yml"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Este app não está no repositório de apps.")
    return {**app_protection.read(path.read_text(encoding="utf-8"), app_id),
            "data_risk": _version_risk(app_id, "HEAD", _container_exists(app_id))}


@app.post("/api/apps/{app_id}/protection")
def set_app_protection(app_id: str, req: ProtectionRequest, request: Request):
    """Aplica as duas proteções de uma vez: um commit e um deploy."""
    actor = _require_admin(request)
    codes = _geo_codes(req.countries) if req.geoblock else []
    _app_repo_ready(app_id)
    if not (REPO_DIR / APPS_DIR / app_id / "docker-compose.yml").exists():
        raise HTTPException(status_code=404, detail="Este app não está no repositório de apps.")
    _check_data_risk(app_id, "HEAD", req.accept_data_loss)  # O deploy recria o container.

    def change(labels: list, direct: bool) -> list:
        labels = app_protection.set_middleware(labels, app_id, "ratelimit", app_protection.rate_config(direct) if req.ratelimit else None)
        return app_protection.set_middleware(labels, app_id, "geoblock", app_protection.geo_config(codes, direct) if codes else None)

    return _patch_app(app_id, change, "Proteção de acesso alterada", f"feat(traefik): proteção de {app_id} ({actor['username']})", deploy=True)


class RouteRequest(BaseModel):
    subdomain: str = ""
    accept_data_loss: bool = False


def _other_app_services(app_id: str) -> list[dict]:
    """Serviços dos outros apps do repositório: para não repetir um endereço já em uso."""
    services = []
    for file in (REPO_DIR / APPS_DIR).glob("*/docker-compose.yml"):
        if file.parent.name == app_id:
            continue
        try:
            doc = yaml.safe_load(file.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            continue
        if isinstance(doc, dict):
            services += [s for s in (doc.get("services") or {}).values() if isinstance(s, dict)]
    return services


@app.get("/api/apps/{app_id}/route")
def app_route_state(app_id: str, request: Request):
    """Endereço atual do app no domínio, para a tela de detalhe. available: false sem rota com domínio."""
    _require_admin(request)
    _app_repo_ready(app_id)
    path = REPO_DIR / APPS_DIR / app_id / "docker-compose.yml"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Este app não está no repositório de apps.")
    service = app_protection.routed_service(yaml.safe_load(path.read_text(encoding="utf-8")) or {}, app_id)
    host = app_address.host_of(app_options.labels_of(service)) if service and DOMAIN else ""
    risk = _version_risk(app_id, "HEAD", _container_exists(app_id))
    if not host:
        return {"available": False, "domain": DOMAIN, "host": "", "subdomain": "", "data_risk": risk}
    return {"available": True, "domain": DOMAIN, "host": host, "subdomain": host.removesuffix(f".{DOMAIN}"), "data_risk": risk}


@app.post("/api/apps/{app_id}/route")
def set_app_route(app_id: str, req: RouteRequest, request: Request):
    """Troca o endereço do app no domínio: um commit e um deploy, como a proteção de acesso."""
    actor = _require_admin(request)
    if not DOMAIN:
        raise HTTPException(status_code=409, detail="Este servidor não tem domínio. O app abre pelo IP e pela porta.")
    try:
        host = f"{app_route.subdomain(req.subdomain)}.{DOMAIN}"
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _app_repo_ready(app_id)
    if not (REPO_DIR / APPS_DIR / app_id / "docker-compose.yml").exists():
        raise HTTPException(status_code=404, detail="Este app não está no repositório de apps.")
    problem = app_route.conflict(_other_app_services(app_id), host)
    if problem:
        raise HTTPException(status_code=409, detail=problem)
    _check_data_risk(app_id, "HEAD", req.accept_data_loss)  # O deploy recria o container.
    return _patch_app(
        app_id,
        lambda labels, direct: app_route.with_host(labels, app_id, host),
        f"Endereço de {app_id} alterado para {host}",
        f"feat(traefik): endereço de {app_id} via VerticeLab ({actor['username']})",
        deploy=True,
    )


@app.post("/api/apps/{app_id}/ratelimit")
def toggle_ratelimit(app_id: str, enabled: bool = Query(...)):
    label = "Rate limit ativado" if enabled else "Rate limit desativado"
    return _patch_app(
        app_id,
        lambda labels, direct: app_protection.set_middleware(labels, app_id, "ratelimit", app_protection.rate_config(direct) if enabled else None),
        label,
        f"feat(traefik): {label.lower()} em {app_id} via VerticeLab",
    )


@app.post("/api/apps/{app_id}/geoblock")
def toggle_geoblock(app_id: str, enabled: bool = Query(...), countries: str = Query("BR")):
    codes = _geo_codes(countries) if enabled else []
    label = "Geoblock ativado" if enabled else "Geoblock desativado"
    return _patch_app(
        app_id,
        lambda labels, direct: app_protection.set_middleware(labels, app_id, "geoblock", app_protection.geo_config(codes, direct) if codes else None),
        label,
        f"feat(traefik): {label.lower()} em {app_id} via VerticeLab",
    )


# ---------- terminal web por container (WebSocket, só administrador e com a senha) ----------
def _open_shell(name: str) -> terminal.Shell:
    client = docker.from_env()
    try:
        container = client.containers.get(name)
    except docker.errors.NotFound:
        raise app_control.AppError(f"O container {name} não foi encontrado.")
    if container.labels.get(app_control.PROJECT_LABEL) == app_control.PLATFORM_PROJECT or name.lower() in PROTECTED_CONTAINERS:
        raise app_control.AppError(f"{name} faz parte do VerticeLab e não abre terminal.")
    if container.status != "running":
        raise app_control.AppError(f"{name} não está rodando.")
    return terminal.Shell(client, container)


@app.websocket("/ws/terminal/{name}")
async def terminal_ws(websocket: WebSocket, name: str):
    """Primeira mensagem: {"password": "..."}. Depois, o protocolo de terminal.py."""
    # Anti cross-site WebSocket: a origem do navegador precisa ser o mesmo host.
    origin = websocket.headers.get("origin", "")
    if origin and urlparse(origin).netloc != websocket.headers.get("host", ""):
        await websocket.close(code=1008)
        return
    # O middleware HTTP não cobre WebSocket: sessão e troca de senha pendente são conferidas aqui.
    token = websocket.cookies.get(authn.SESSION_COOKIE)
    user = authn.user_from_token(token)
    if not user or user["must_change_password"] or not CONTAINER_NAME_RE.match(name):
        await websocket.close(code=1008)
        return

    def still_admin() -> bool:
        actor = authn.user_from_token(token)
        return bool(actor) and authn.user_role(authn.get_user(actor["username"]) or {}) == "admin"

    async def refuse(message: str) -> None:
        await websocket.send_text(json.dumps({"error": message}))
        await websocket.close(code=1008)

    await websocket.accept()
    try:
        first = json.loads(await asyncio.wait_for(websocket.receive_text(), timeout=15))
        password = str(first.get("password", ""))
    except WebSocketDisconnect:
        return
    except (asyncio.TimeoutError, ValueError, AttributeError):
        await refuse("Digite a sua senha para abrir o terminal.")
        return
    action = f"terminal em {name}"
    try:
        await asyncio.to_thread(_confirm_admin, websocket, password)
        # Registra antes de abrir: sem registro, não há terminal.
        host_admin.record(user["username"], action, "pedido")
        shell = await asyncio.to_thread(_open_shell, name)
    except HTTPException as exc:
        _log_activity("terminal", f"recusado para {user['username']} em {name}")
        await refuse(str(exc.detail))
        return
    except app_control.AppError as exc:
        host_admin.record(user["username"], action, f"falhou: {exc}")
        await refuse(str(exc))
        return
    except (docker.errors.DockerException, OSError) as exc:
        print(f"[terminal] {type(exc).__name__}: {exc}", flush=True)
        await refuse("Não foi possível abrir o terminal deste container.")
        return

    _log_activity("terminal", f"{user['username']} abriu o terminal de {name}")
    try:
        await websocket.send_text(json.dumps({"ready": True}))
        reason = await terminal.serve(websocket, shell, still_admin)
    except WebSocketDisconnect:
        await asyncio.to_thread(shell.close)
        reason = "fechado"
    host_admin.record(user["username"], action, f"encerrado: {reason}")
    try:
        await websocket.close(code=1000, reason=reason)
    except RuntimeError:
        pass  # O navegador já tinha saído.


BASE_DIR = Path(__file__).resolve().parent
LEGACY_INDEX = BASE_DIR / "static" / "index.html"
# Build do front novo (frontend/dist) copiado para a imagem pelo Dockerfile.
# Em desenvolvimento, aponte FRONTEND_DIST_DIR para ../frontend/dist.
FRONTEND_DIST = Path(os.getenv("FRONTEND_DIST_DIR", BASE_DIR / "frontend-dist"))

app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


def _frontend_index() -> FileResponse:
    index_file = FRONTEND_DIST / "index.html"
    if not index_file.is_file():
        raise HTTPException(
            status_code=503,
            detail="Front novo não compilado. Rode o build de frontend/ ou use /legado.",
        )
    return FileResponse(index_file)


@app.get("/")
def index():
    """Raiz: front novo (Svelte compilado)."""
    return _frontend_index()


@app.get("/legado")
def legacy_index():
    """Front antigo preservado, com as funções ainda não migradas."""
    return FileResponse(LEGACY_INDEX)


# ---------- autenticação: login, sessão e troca de senha ----------
# Todas as rotas /api exigem sessão, exceto access.PUBLIC_PATHS. As demais regras por papel estão em access.py.
# Com senha pendente de troca, só estas rotas funcionam.
# Enquanto a senha padrão não foi trocada, o assistente precisa ler o estado do setup
# para abrir a etapa de senha (leitura apenas, sem dados sensíveis).
AUTH_PASSWORD_CHANGE_PATHS = {"/api/auth/password", "/api/auth/me", "/api/auth/logout", "/api/setup/status"}


@app.middleware("http")
async def require_session(request: Request, call_next):
    # O caminho vem do scope, o mesmo que escolhe a rota. request.url é montado com o cabeçalho Host,
    # que o cliente controla: "Host: x/y?" fazia qualquer rota parecer pública.
    path = request.scope["path"]
    if not path.startswith("/api/") or path in access.PUBLIC_PATHS:
        return await call_next(request)
    user = authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE))
    if not user:
        return JSONResponse({"detail": "Não autenticado."}, status_code=401)
    if user["must_change_password"] and path not in AUTH_PASSWORD_CHANGE_PATHS:
        return JSONResponse({"detail": "password_change_required"}, status_code=403)
    record = authn.get_user(user["username"])
    admin = bool(record) and authn.user_role(record) == "admin"
    if not admin and not access.user_allowed(request.method, path):
        return JSONResponse({"detail": "Só administradores podem fazer isto."}, status_code=403)
    return await call_next(request)


def _sync_panels(username: str, password: str, previous: str = "") -> list[str]:
    """Deixa o Komodo e o Kopia com a senha do administrador principal. Outras contas não mexem neles."""
    with admin_sync.sync_lock:
        # Conferida já com a vez: uma troca mais recente não pode ser desfeita por um login anterior.
        user = authn.check_credentials(username, password)
        if not user or user["must_change_password"] or not authn.is_main_admin(username):
            return []
        warnings = admin_sync.sync_admin_password(username, password, previous)
    for warning in warnings:
        _log_activity("auth", warning)
        print(f"[senha] {warning}", flush=True)
    return warnings


class LoginRequest(BaseModel):
    username: str
    password: str


class PasswordChangeRequest(BaseModel):
    current: str
    new: str


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


@app.post("/api/auth/login")
def auth_login(req: LoginRequest, request: Request, response: Response, tasks: BackgroundTasks):
    ip = _client_ip(request)
    username = req.username.strip()
    if authn.is_locked(ip):
        raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde 5 minutos.")
    user = authn.check_credentials(username, req.password)
    if not user:
        authn.register_failure(ip)
        _log_activity("auth", f"login falhou para '{username[:40]}' de {ip}")
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos.")
    authn.clear_failures(ip)
    if authn.totp_enabled(user["username"]):
        # Senha certa, mas falta o código do app: nenhuma sessão ainda.
        _log_activity("auth", f"senha aceita para {user['username']}, aguardando segundo fator ({ip})")
        return {"status": "totp_required", "pending": authn.create_pending_login(user["username"])}
    token = authn.create_session(user["username"])
    response.set_cookie(
        authn.SESSION_COOKIE, token, max_age=authn.SESSION_TTL, httponly=True, samesite="strict", path="/"
    )
    _log_activity("auth", f"login de {user['username']} ({ip})")
    tasks.add_task(_sync_panels, user["username"], req.password)
    return user


class TotpLoginRequest(BaseModel):
    pending: str = Field(max_length=200)
    code: str = Field(max_length=32)


class TotpCodeRequest(BaseModel):
    code: str = Field(max_length=32)


class TotpDisableRequest(BaseModel):
    password: str = Field(max_length=500)


@app.post("/api/auth/login/totp")
def auth_login_totp(req: TotpLoginRequest, request: Request, response: Response):
    """Segunda etapa do login de uma conta com segundo fator. Aceita código do app ou de recuperação."""
    ip = _client_ip(request)
    if authn.is_locked(ip):
        raise HTTPException(status_code=429, detail="Muitas tentativas. Aguarde 5 minutos.")
    username = authn.take_pending_login(req.pending, req.code)
    if not username:
        authn.register_failure(ip)
        _log_activity("auth", f"segundo fator recusado ({ip})")
        raise HTTPException(status_code=401, detail="Código inválido ou expirado. Volte e entre de novo.")
    authn.clear_failures(ip)
    token = authn.create_session(username)
    response.set_cookie(
        authn.SESSION_COOKIE, token, max_age=authn.SESSION_TTL, httponly=True, samesite="strict", path="/"
    )
    _log_activity("auth", f"login de {username} com segundo fator ({ip})")
    record = authn.get_user(username) or {}
    return {"username": username, "must_change_password": bool(record.get("must_change_password")), "role": authn.user_role(record)}


@app.get("/api/auth/totp")
def auth_totp_status(request: Request):
    user = _require_session(request)
    return {"enabled": authn.totp_enabled(user["username"])}


@app.post("/api/auth/totp/setup")
def auth_totp_setup(request: Request):
    user = _require_session(request)
    try:
        secret, uri = authn.totp_begin_setup(user["username"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"secret": secret, "uri": uri}


@app.post("/api/auth/totp/enable")
def auth_totp_enable(req: TotpCodeRequest, request: Request):
    user = _require_session(request)
    try:
        recovery = authn.totp_confirm_setup(user["username"], req.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("auth", f"segundo fator ativado para {user['username']}")
    return {"recovery_codes": recovery}


@app.post("/api/auth/totp/disable")
def auth_totp_disable(req: TotpDisableRequest, request: Request):
    user = _require_session(request)
    try:
        authn.totp_disable(user["username"], req.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("auth", f"segundo fator desativado para {user['username']}")
    return {"status": "ok"}


@app.get("/api/auth/me")
def auth_me(request: Request):
    user = authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    record = authn.get_user(user["username"]) or {}
    return {
        "username": user["username"],
        "must_change_password": user["must_change_password"],
        "role": authn.user_role(record),
        "language": record.get("language", authn.LEGACY_LANGUAGE),
    }


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response):
    authn.destroy_session(request.cookies.get(authn.SESSION_COOKIE))
    response.delete_cookie(authn.SESSION_COOKIE, path="/")
    return {"status": "logged_out"}


@app.post("/api/auth/password")
def auth_password(req: PasswordChangeRequest, request: Request):
    user = authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    try:
        authn.change_password(user["username"], req.current, req.new, keep_token=user["token"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("auth", f"senha alterada por {user['username']}")
    warnings = _sync_panels(user["username"], req.new, req.current)
    message = "Senha alterada com sucesso. Outras sessões foram encerradas."
    if warnings:
        message += " Atenção: " + " ".join(warnings)
    return {"status": "saved", "message": message, "warnings": warnings}


authn.ensure_auth_store()


# ---------- assistente de primeiro uso (configuração no Postgres) ----------
class SetupConfigRequest(BaseModel):
    repo_url: str
    branch: str = "main"
    git_user_email: str = ""
    github_token: str = ""
    forget_token: bool = False  # descarta o token salvo se ele for de outro servidor
    check: bool = False  # consulta o repositório com o token (última etapa antes de concluir)


class SetupResetRequest(BaseModel):
    confirm: str


@app.on_event("startup")
def close_traefik_dashboard():
    def _close():
        try:
            if infra_apply.close_traefik_dashboard():
                _log_activity("traefik", "painel do Traefik fechado para o domínio")
        except (OSError, RuntimeError, subprocess.SubprocessError, docker.errors.DockerException) as exc:
            print(f"[traefik] o painel dele continua aberto no domínio: {exc}", flush=True)

    # Recriar o Traefik leva alguns segundos e não pode atrasar o painel.
    threading.Thread(target=_close, daemon=True, name="traefik-dashboard").start()


@app.on_event("startup")
def start_setup_schema():
    try:
        admin_sync.ensure_kopia_login()
    except (OSError, RuntimeError) as exc:
        print(f"[kopia] login não preparado: {exc}", flush=True)
    try:
        setupdb.ensure_schema()
        _apply_pending_config()
    except Exception as exc:
        # Não derruba o app: a UI mostra o estado do banco em /api/setup/status.
        print(f"[setup] banco de configuração indisponível: {type(exc).__name__}", flush=True)


def _apply_pending_config() -> None:
    """Instalações concluídas antes de o assistente gravar o infra/.env: aplica o que ficou só no banco."""
    if not admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY) or admin_sync.read_setting("DOMAIN"):
        return
    cfg = setupdb.get_config()
    if not cfg.get("domain"):
        return
    infra_apply.write_env(cfg)
    _load_platform_config()
    infra_apply.recreate_ui()


def _require_session(request: Request) -> dict:
    user = authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE))
    if not user:
        raise HTTPException(status_code=401, detail="Não autenticado.")
    return user


def _db(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        print(f"[setup] erro no banco de configuração: {type(exc).__name__}", flush=True)
        raise HTTPException(status_code=503, detail="Banco de configuração indisponível.")


def _setup_status() -> dict:
    # A marca de instalação fica no infra/.env: vale mesmo com o banco fora do ar.
    installed_at = admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY) or None
    try:
        # Cria a tabela aqui também: no início do painel o banco pode ainda não aceitar conexão.
        setupdb.ensure_schema()
        cfg = setupdb.get_config()
    except Exception as exc:
        print(f"[setup] status indisponível: {type(exc).__name__}", flush=True)
        error = "password" if "password authentication failed" in str(exc) else "unavailable"
        return {"db_ok": False, "db_error": error, "complete": bool(installed_at), "installed_at": installed_at, "steps": {}}
    return {
        "db_ok": True,
        "complete": bool(installed_at),
        "installed_at": installed_at,
        "steps": {
            "domain": bool(cfg.get("exposure") or cfg.get("domain")),
            "repo": bool(cfg.get("repo_url")),
            "github_token": bool(cfg.get("github_token")),
        },
    }


class SetupAccountRequest(BaseModel):
    username: str
    password: str
    current: str = ""  # senha atual, para corrigir a conta ao voltar à primeira etapa
    language: str = ""  # idioma escolhido no início do assistente (vazio: inglês)


@app.get("/api/setup/status")
def setup_status(request: Request):
    status = _setup_status()
    status["needs_account"] = authn.is_first_run()
    status["boot_id"] = BOOT_ID
    status["authenticated"] = bool(authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE)))
    if status["authenticated"] and _is_admin(request) and status["db_ok"] and not status["complete"]:
        # Para retomar de onde parou. Os tokens nunca são devolvidos, só se existem.
        cfg = _db(setupdb.get_config)
        status["saved"] = {
            key: cfg.get(key, "")
            for key in ("domain", "exposure", "acme_email", "repo_url", "branch", "git_user_email")
        }
        status["saved"]["username"] = _require_session(request)["username"]
        status["saved"]["tunnel_token"] = bool(cfg.get("cloudflare_tunnel_token"))
    return status


@app.post("/api/setup/account")
def setup_create_account(req: SetupAccountRequest, request: Request, response: Response, tasks: BackgroundTasks):
    """Primeira etapa do assistente: cria o administrador. Depois, só ele mesmo a corrige, até concluir."""
    cfg = _db(setupdb.get_config)
    if cfg.get("completed") == "1" or admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY):
        raise HTTPException(status_code=409, detail="Configuração já concluída. Entre no painel.")
    username = req.username.strip()
    previous = ""
    try:
        if authn.is_first_run():
            authn.create_first_admin(username, req.password, req.language or authn.DEFAULT_LANGUAGE)
        else:
            actor = authn.user_from_token(request.cookies.get(authn.SESSION_COOKIE))
            if not actor or not _is_admin(request):
                raise PermissionError
            authn.replace_first_admin(actor["username"], req.current, username, req.password, req.language)
            previous = req.current
    except PermissionError:
        raise HTTPException(status_code=409, detail="Administrador já criado. Entre no painel.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    token = authn.create_session(username)
    response.set_cookie(
        authn.SESSION_COOKIE, token, max_age=authn.SESSION_TTL, httponly=True, samesite="strict", path="/"
    )
    _log_activity("auth", f"administrador {'alterado' if previous else 'criado'} no assistente: {username}")
    tasks.add_task(_sync_panels, username, req.password, previous)
    return {"username": username, "must_change_password": False}


@app.post("/api/setup/config")
def setup_save_config(req: SetupConfigRequest, request: Request):
    _require_admin(request)
    repo = req.repo_url.strip()
    if not infra_apply.REPO_URL_RE.match(repo):
        raise HTTPException(status_code=400, detail="Informe a URL HTTPS do repositório.")
    branch = req.branch.strip() or "main"
    if not re.match(r"^[A-Za-z0-9._/-]{1,100}$", branch):
        raise HTTPException(status_code=400, detail="Branch inválida.")
    email = req.git_user_email.strip()
    if email and not infra_apply.EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="E-mail dos commits inválido.")
    values = {"repo_url": repo, "branch": branch, "git_user_email": email}
    token = req.github_token.strip()
    if token:
        if not infra_apply.TOKEN_RE.match(token):
            raise HTTPException(status_code=400, detail="Token do GitHub inválido: há espaços ou caracteres que não fazem parte dele.")
        values["github_token"] = token
    saved = _db(setupdb.get_config)
    if req.forget_token and not token and not infra_apply.same_host(repo, saved.get("repo_url", "")):
        # Voltou no assistente e trocou de servidor Git: a etapa seguinte pede o token novo.
        saved = {**saved, "github_token": ""}
        values["github_token"] = ""
    if not token and saved.get("github_token") and not infra_apply.same_host(repo, saved.get("repo_url", "")):
        raise HTTPException(status_code=400, detail="O token salvo é de outro servidor. Informe o token deste repositório.")
    warning = ""
    if req.check:
        try:
            warning = infra_apply.check_repo(repo, branch, token or saved.get("github_token", ""))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    _db(setupdb.set_config, values)
    _log_activity("setup", "configuração do repositório salva")
    return {**_setup_status(), "warning": warning}


class SetupDomainRequest(BaseModel):
    domain: str = ""  # vazio: acesso só pelo IP
    cloudflare_tunnel_token: str = ""
    exposure: str = "tunnel"  # "tunnel" (Cloudflare) ou "direct" (portas 80/443 com HTTPS automático)
    acme_email: str = ""


DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
# Serviços que o assistente sobe depois do domínio. verticelab-ui e o Postgres
# já estão no ar (install.sh) e ficam de fora: não dá para o painel se recriar.
DEPS_SERVICES = ["traefik", "cloudflared", "komodo-mongo", "komodo-core", "komodo-periphery", "kopia"]


@app.post("/api/setup/domain")
def setup_save_domain(req: SetupDomainRequest, request: Request):
    _require_admin(request)
    domain = req.domain.strip().lower()
    if not domain:
        _db(setupdb.set_config, {"domain": "", "exposure": "local", "cloudflare_tunnel_token": "", "acme_email": ""})
        _stop_setup_tunnel()
        _log_activity("setup", "acesso só pelo IP, sem domínio")
        return _setup_status()
    if not DOMAIN_RE.match(domain):
        raise HTTPException(status_code=400, detail="Informe um domínio válido, como exemplo.com, ou deixe em branco.")
    exposure = req.exposure.strip().lower()
    if exposure not in ("tunnel", "direct"):
        raise HTTPException(status_code=400, detail="Escolha tunnel ou direct para a exposição.")
    values = {"domain": domain, "exposure": exposure}
    if exposure == "tunnel":
        try:
            token = infra_apply.parse_tunnel_token(req.cloudflare_tunnel_token)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if token:
            values["cloudflare_tunnel_token"] = token
    else:
        # Modo direto não usa token: limpa um eventual token salvo antes.
        values["cloudflare_tunnel_token"] = ""
        email = req.acme_email.strip()
        if email and not infra_apply.EMAIL_RE.match(email):
            raise HTTPException(status_code=400, detail="E-mail do certificado inválido.")
        values["acme_email"] = email
    _db(setupdb.set_config, values)
    if exposure == "direct":
        _stop_setup_tunnel()
    _log_activity("setup", "domínio salvo")
    return _setup_status()


def _stop_setup_tunnel() -> None:
    """Desliga o túnel que o assistente já tinha ligado. Depois de concluir, ele não é mais do assistente."""
    if admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY):
        return
    try:
        infra_apply.stop_tunnel()
    except (OSError, docker.errors.DockerException) as exc:
        # A conclusão tenta de novo: remove o que a configuração salva não usa.
        print(f"[setup] túnel não desligado: {type(exc).__name__}", flush=True)


@app.post("/api/setup/tunnel")
def setup_start_tunnel(request: Request):
    """Liga o túnel com o token salvo. A Cloudflare só segue na tela dela depois desta conexão."""
    _require_admin(request)
    if admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY):
        raise HTTPException(status_code=409, detail="Configuração já concluída.")
    cfg = _db(setupdb.get_config)
    if cfg.get("exposure") != "tunnel" or not cfg.get("cloudflare_tunnel_token"):
        raise HTTPException(status_code=400, detail="Informe o token do túnel antes de conectar.")
    if not _setup_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="Já há uma operação em andamento. Aguarde alguns instantes.")
    try:
        infra_apply.start_tunnel(cfg["cloudflare_tunnel_token"])
        state = infra_apply.tunnel_state()
    except (OSError, RuntimeError, subprocess.TimeoutExpired, docker.errors.DockerException) as exc:
        detail = exc if isinstance(exc, RuntimeError) else type(exc).__name__
        print(f"[setup] túnel não ligado: {detail}", flush=True)
        raise HTTPException(status_code=500, detail="O token foi salvo, mas o servidor não conseguiu ligar o túnel. Veja os logs do verticelab-ui.")
    finally:
        _setup_lock.release()
    _log_activity("setup", "túnel da Cloudflare ligado")
    return {"state": state}


@app.get("/api/setup/tunnel")
def setup_tunnel(request: Request):
    """Estado da conexão com a Cloudflare. O token não é devolvido."""
    _require_admin(request)
    try:
        return {"state": infra_apply.tunnel_state()}
    except docker.errors.DockerException:
        raise HTTPException(status_code=503, detail="O Docker não respondeu.")


@app.get("/api/setup/access")
async def setup_access(request: Request):
    """Endereços de acesso local e público para a configuração salva."""
    _require_session(request)
    cfg = _db(setupdb.get_config)
    domain, exposure = cfg.get("domain", ""), cfg.get("exposure", "local")
    # O IP que o navegador já usou é o mais confiável; senão, o da interface principal do servidor.
    host = request.url.hostname or ""
    lan = host if host_net.is_private_ipv4(host) else admin_sync.read_setting("LAN_IP") or host_net.lan_ip()
    try:
        wan = await _cached_async("wan_ip", 600, _fetch_wan_ip)
    except httpx.HTTPError:
        wan = ""
    local = [{"name": "Painel", "url": f"http://{lan}:8000"}] if lan else []
    if not domain and lan:
        local.append({"name": "Komodo", "url": f"http://{lan}:9120"})
    public, note = [], ""
    if domain and (exposure == "direct" or cfg.get("cloudflare_tunnel_token")):
        public = [
            {"name": name, "url": f"https://{sub}.{domain}"}
            for name, sub in (("Painel", "vertice"), ("Komodo", "komodo"), ("Kopia", "kopia"))
        ]
        note = (
            "O DNS precisa apontar para este servidor, com as portas 80 e 443 liberadas."
            if exposure == "direct"
            else "No painel da Cloudflare, aponte estes endereços do túnel para http://verticelab-traefik:80."
        )
    elif domain:
        note = "Sem o token do túnel, não há acesso público pelo domínio."
    elif wan:
        public = [{"name": "Painel", "url": f"http://{wan}:8000"}]
        note = "Só abre fora da sua rede se a porta 8000 do roteador chegar a este servidor. É HTTP, sem criptografia: prefira uma VPN."
    else:
        note = "Não foi possível descobrir o IP público agora."
    return {"lan_ip": lan, "wan_ip": wan, "local": local, "public": public, "public_note": note}


async def _panel_opens(url: str) -> bool:
    """O endereço público chega a este mesmo painel? Compara o identificador desta execução."""
    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            r = await client.get(f"{url}/api/setup/status")
        if r.is_redirect:
            # O Cloudflare Access na frente pede o login dele antes: o endereço também funciona.
            return (urlparse(r.headers.get("location", "")).hostname or "").endswith(".cloudflareaccess.com")
        return r.status_code == 200 and r.json().get("boot_id") == BOOT_ID
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


@app.get("/api/setup/public-address")
async def setup_public_address():
    """Endereço do painel no domínio e se ele já abre. Sem login: a tela de entrada pelo IP também usa."""
    if not DOMAIN or not admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY):
        return {"url": "", "open": False}
    url = f"https://vertice.{DOMAIN}"

    async def check():
        return {"url": url, "open": await _panel_opens(url)}

    return await _cached_async(f"public_address:{url}", 5, check)


@app.get(app_address.CHECK_PATH)
def address_check():
    """Prova de que um domínio chega a este servidor: o Traefik entrega aqui este caminho, em qualquer domínio."""
    return JSONResponse({"boot_id": BOOT_ID}, headers={"Cache-Control": "no-store"})


@app.get("/api/apps/{name}/address")
async def app_public_address(name: str, request: Request):
    """Testa o endereço do app no domínio. state: none, ok, wrong (com o motivo em message) ou unknown."""
    _require_admin(request)
    if not PUBLISH_ID_RE.fullmatch(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido.")
    path = REPO_DIR / APPS_DIR / name / "docker-compose.yml"
    service = app_options.services(path.read_text(encoding="utf-8")).get(name) if path.exists() else None
    host = app_address.host_of(app_options.labels_of(service or {})) if DOMAIN else ""
    if not host:
        return {"state": "none", "url": "", "message": ""}
    return await _cached_async(f"address:{name}:{host}", 3, lambda: _check_address(name, host))


async def _check_address(name: str, host: str) -> dict:
    def answer(state: str, message: str = "") -> dict:
        return {"state": state, "url": f"https://{host}", "message": message}

    async with httpx.AsyncClient(timeout=6.0) as client:
        try:
            r = await client.get(f"{TRAEFIK_API_URL}/api/http/routers")
            r.raise_for_status()
            problem = app_address.route_problem(r.json(), host)
        except (httpx.HTTPError, ValueError):
            problem = "O Traefik deste servidor não responde."
        if problem:
            return answer("wrong", f"{problem} {await asyncio.to_thread(_container_problem, name)}".strip())
        reached = await app_address.reach(client, host, BOOT_ID)
        if reached in ("other", "offline"):
            try:
                direct = (await asyncio.to_thread(_db, setupdb.get_config)).get("exposure") == "direct"
            except Exception:
                direct = False
            what = "leva a outro servidor, não a este" if reached == "other" else "não abre pela internet"
            return {**answer("wrong", f"O app está instalado, mas {host} {what}. {app_address.fix_help(host, direct)}"), "host": host}
        if reached == "unknown":
            return answer("unknown", f"Não deu para confirmar daqui se {host} chega a este servidor. Abra o endereço para conferir.")
        try:
            code = (await client.get(f"https://{host}/")).status_code
        except httpx.HTTPError:
            code = 504
    if code in (502, 503, 504):
        return answer("wrong", "O endereço chega a este servidor, mas o app não responde. Ele pode estar iniciando, ou a porta interna está errada.")
    return answer("ok")


def _container_problem(name: str) -> str:
    try:
        return app_address.container_problem(docker.from_env().containers.get(name).attrs)
    except docker.errors.NotFound:
        return app_address.container_problem(None)
    except docker.errors.DockerException:
        return ""


def _setup_services(cfg: dict) -> list[str]:
    """Serviços que a configuração usa.

    Sem token do túnel o cloudflared não tem o que rodar: fica de fora (inclusive no modo direto).
    Sem domínio o Traefik não tem rotas para atender.
    """
    tunnel = cfg.get("cloudflare_tunnel_token") and cfg.get("exposure") != "direct"
    off = {name for name, on in (("cloudflared", tunnel), ("traefik", cfg.get("domain"))) if not on}
    return [name for name in DEPS_SERVICES if name not in off]


# Etapa em curso da conclusão, lida pela tela enquanto espera.
_setup_phase = ""
_setup_lock = threading.Lock()


def _set_phase(text: str) -> None:
    global _setup_phase
    _setup_phase = text


@app.get("/api/setup/progress")
def setup_progress(request: Request):
    """Etapa em curso e estado de cada serviço, durante a conclusão do assistente."""
    _require_session(request)
    try:
        services = infra_apply.service_states(_setup_services(_db(setupdb.get_config)))
    except docker.errors.DockerException:
        services = []
    return {"phase": _setup_phase, "services": services}


def _setup_deps(cfg: dict) -> list[str]:
    """Grava o infra/.env e sobe Traefik, Cloudflare, Komodo e Kopia com o docker compose do host. Devolve avisos."""
    try:
        infra_apply.infra_dir()
        infra_apply.write_env(cfg)
    except (OSError, RuntimeError) as exc:
        print(f"[setup] infra/.env não gravado: {exc}", flush=True)
        raise HTTPException(status_code=500, detail="Infra não encontrada: rode o install.sh.")
    services = _setup_services(cfg)
    skip = [name for name in DEPS_SERVICES if name in ("cloudflared", "traefik") and name not in services]
    _set_phase("Baixando e iniciando os serviços")
    try:
        for name in skip:
            infra_apply.remove_container(f"verticelab-{name}")
        result = infra_apply.run_compose("up", "-d", *services)
    except (OSError, subprocess.TimeoutExpired, docker.errors.DockerException) as exc:
        print(f"[setup] falha ao rodar docker compose: {type(exc).__name__}", flush=True)
        raise HTTPException(status_code=500, detail="Não foi possível subir as dependências.")
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "").strip()[-600:]
        print(f"[setup] docker compose saiu com {result.returncode}: {tail}", flush=True)
        raise HTTPException(status_code=500, detail="Falha ao subir as dependências. Veja os logs do verticelab-ui.")
    warnings = []
    if "cloudflared" in services:
        _set_phase("Conectando à Cloudflare")
        tunnel = infra_apply.wait_tunnel()
        if tunnel == "rejected":
            raise HTTPException(
                status_code=400,
                detail="A Cloudflare recusou o token do túnel. Volte à etapa Acesso e informe outro token ou use o acesso direto.",
            )
        if tunnel != "connected":
            # O resto não depende do túnel, e o cloudflared continua tentando sozinho.
            services.remove("cloudflared")
            warnings.append(
                "O túnel ainda não conectou à Cloudflare, e o domínio não abre até lá. O servidor continua tentando. "
                "Confira se a rede dele libera a saída pela porta 7844, em UDP e TCP."
            )
    _set_phase("Verificando se os serviços respondem")
    pending = infra_apply.wait_services(services)
    if pending:
        names = ", ".join(s["label"] for s in pending)
        logs = " ou ".join(f"docker logs verticelab-{s['name']}" for s in pending[:2])
        raise HTTPException(status_code=500, detail=f"Não ficou pronto: {names}. Tente de novo. Se continuar, veja no servidor: {logs}.")
    _log_activity("setup", "dependências do Traefik/Cloudflare/Komodo/Kopia no ar")
    return warnings


@app.post("/api/setup/complete")
def setup_complete(request: Request):
    actor = _require_admin(request)
    if not _setup_lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A configuração já está sendo concluída. Aguarde alguns instantes.")
    try:
        return _finish_setup(actor)
    finally:
        _set_phase("")
        _setup_lock.release()


def _finish_setup(actor: dict) -> dict:
    cfg = _db(setupdb.get_config)
    if not cfg.get("repo_url"):
        raise HTTPException(status_code=400, detail="Configure o repositório antes de concluir.")
    if not cfg.get("exposure"):
        raise HTTPException(status_code=400, detail="Escolha a forma de acesso antes de concluir.")
    warnings = _setup_deps(cfg)
    _set_phase("Preparando o Komodo")
    try:
        komodo_setup.ensure_ready()
    except (admin_sync.KomodoError, httpx.HTTPError, OSError, RuntimeError) as exc:
        # Os serviços estão no ar: a instalação vale, e a publicação tenta de novo.
        print(f"[setup] Komodo não preparado: {type(exc).__name__}: {exc}", flush=True)
        warnings.append(f"O Komodo está no ar, mas ainda não instala apps: {exc or type(exc).__name__}.")
    _db(setupdb.set_config, {"completed": "1"})
    # Marca de instalação: enquanto ela existir no infra/.env, a rota padrão é o login.
    admin_sync.write_setting(admin_sync.INSTALLED_AT_KEY, time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    config_history.before_change(actor["username"])
    config_history.record_change(actor["username"], "Assistente de primeiro uso concluído")
    _load_platform_config()
    _log_activity("setup", "assistente de primeiro uso concluído")
    # As rotas do domínio são labels do container do painel: só mudam recriando-o.
    restarting = True
    try:
        infra_apply.recreate_ui()
    except Exception as exc:
        restarting = False
        print(f"[setup] falha ao recriar o painel: {type(exc).__name__}: {exc}", flush=True)
        _log_activity("setup", "painel não recriado: rode o install.sh de novo para abrir pelo domínio")
    return {**_setup_status(), "restarting": restarting, "boot_id": BOOT_ID, "warnings": warnings}


@app.post("/api/setup/reset")
def setup_reset(req: SetupResetRequest, request: Request):
    global ALERTS
    # Livre só enquanto não há administrador. Depois disso, só um administrador recomeça.
    installed = bool(admin_sync.read_setting(admin_sync.INSTALLED_AT_KEY))
    if installed or not authn.is_first_run():
        _require_admin(request)
    if req.confirm != "RESETAR":
        raise HTTPException(status_code=400, detail="Digite RESETAR para confirmar.")
    _db(setupdb.reset)
    _stop_setup_tunnel()
    admin_sync.write_setting(admin_sync.INSTALLED_AT_KEY, "")
    infra_apply.clear_env()
    _load_platform_config()
    authn.reset_store()
    wallpapers.remove_all()
    home_widgets.remove_all()
    HISTORY.clear()
    ALERT_SETTINGS.clear()
    ALERTS = alerts.Tracker(HISTORY, time.time())
    host_files.reset_roots()
    _log_activity("setup", "voltou ao estado inicial")
    return _setup_status()


class UserCreateRequest(BaseModel):
    username: str
    password: str
    role: str = "user"
    language: str = ""  # vazio: inglês, o idioma padrão de conta nova


class LanguageRequest(BaseModel):
    language: str


@app.get("/api/users")
def users_list(request: Request):
    _require_session(request)
    return {"users": authn.list_users(), "languages": authn.SUPPORTED_LANGUAGES}


@app.post("/api/users")
def users_create(req: UserCreateRequest, request: Request):
    actor = _require_session(request)
    if authn.user_role(authn.get_user(actor["username"]) or {}) != "admin":
        raise HTTPException(status_code=403, detail="Só administradores criam usuários.")
    try:
        authn.create_user(req.username.strip(), req.password, req.role, req.language or authn.DEFAULT_LANGUAGE)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("usuários", f"usuário criado: {req.username.strip()} ({req.role})")
    return authn.list_users()


@app.delete("/api/users/{username}")
def users_delete(username: str, request: Request):
    actor = _require_session(request)
    if authn.user_role(authn.get_user(actor["username"]) or {}) != "admin":
        raise HTTPException(status_code=403, detail="Só administradores removem usuários.")
    try:
        authn.delete_user(username, actor["username"])
    except KeyError:
        raise HTTPException(status_code=404, detail="Usuário não encontrado.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    wallpapers.remove(username)
    home_widgets.remove_owner(username)
    _log_activity("usuários", f"usuário removido: {username}")
    return authn.list_users()


@app.post("/api/auth/language")
def auth_language(req: LanguageRequest, request: Request):
    actor = _require_session(request)
    try:
        authn.set_language(actor["username"], req.language)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"language": req.language}


@app.get("/{path:path}")
def frontend_fallback(path: str):
    """Assets do dist e fallback da SPA.

    Registrado por último para não sombrear /api/*, /static nem /legado.
    Erro de API continua JSON; arquivo com extensão que não existe é 404,
    não HTML disfarçado.
    """
    if path.startswith("api/"):
        return JSONResponse({"detail": "Não encontrado."}, status_code=404)
    candidate = (FRONTEND_DIST / path).resolve()
    try:
        candidate.relative_to(FRONTEND_DIST.resolve())
    except ValueError:
        return JSONResponse({"detail": "Não encontrado."}, status_code=404)
    if candidate.is_file():
        return FileResponse(candidate)
    if Path(path).suffix:
        return JSONResponse({"detail": "Não encontrado."}, status_code=404)
    return _frontend_index()
