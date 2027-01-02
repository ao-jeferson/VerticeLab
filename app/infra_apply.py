"""Aplica a configuração do assistente na infra: grava o infra/.env e roda o docker compose.

O infra/.env é a fonte única lida pelo Compose. O Postgres guarda o que o assistente
coletou; ao concluir, os valores vão para o .env e o painel é recriado para lê-los.
"""
from __future__ import annotations


from __future__ import annotations
import base64
import binascii
import json
import os
import re
import socket
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import docker
import httpx

import admin_sync
import host_net
import panel_routes

UI_CONTAINER = "verticelab-ui"
CLOUDFLARED_CONTAINER = "verticelab-cloudflared"
TUNNEL_METRICS_PORT = 20241  # a mesma do docker-compose.yml
TRAEFIK_CONTAINER = "verticelab-traefik"
HELPER_CONTAINER = "verticelab-recreate"

REPO_URL_RE = re.compile(r"^https://[^\s$'\"\\`#]+$")
EMAIL_RE = re.compile(r"^[^@\s$'\"\\`#=]+@[^@\s$'\"\\`#=]+\.[^@\s$'\"\\`#=]+$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_.\-+/=~:]+$")


def same_host(url: str, other: str) -> bool:
    """O token do Git só vale para o servidor em que foi salvo."""
    a, b = urlsplit(url), urlsplit(other)
    return bool(a.netloc) and (a.scheme, a.netloc.lower()) == (b.scheme, b.netloc.lower())


# Variáveis do infra/.env que pertencem ao assistente (o reset esvazia todas).
WIZARD_KEYS = (
    "DOMAIN", "CLOUDFLARE_TUNNEL_TOKEN", "ACME_EMAIL",
    "TRAEFIK_ENTRYPOINT", "TRAEFIK_TLS", "TRAEFIK_CERTRESOLVER",
    "GIT_REPO_URL", "GIT_BRANCH", "GIT_USER_EMAIL", "GITHUB_TOKEN",
)


def panel_middlewares(domain: str, authelia_on: bool | None) -> str:
    """Middleware do router do painel. Só com domínio e Authelia confirmado ligado: sem o middleware
    o Traefik não atende o painel pelo domínio. Por IP o painel não passa por aqui."""
    return "authelia@docker" if domain and authelia_on is True else ""


AUTHELIA_SECRET_KEYS = ("AUTHELIA_SESSION_SECRET", "AUTHELIA_JWT_SECRET", "AUTHELIA_STORAGE_KEY")


def proxy_secret_env(current: dict) -> dict:
    """Segredo que o Traefik põe em cada pedido ao painel. Gerado no servidor, só quando falta. Nunca logar."""
    import secrets as _secrets

    return {} if current.get("VERTICELAB_PROXY_SECRET") else {"VERTICELAB_PROXY_SECRET": _secrets.token_urlsafe(48)}


def authelia_secrets_env(current: dict) -> dict:
    """Segredos do Authelia no infra/.env. Gerados só quando faltam: trocar um deles derruba o login."""
    import secrets as _secrets

    out = {}
    for key in AUTHELIA_SECRET_KEYS:
        if not current.get(key):
            out[key] = _secrets.token_urlsafe(48)
    return out


def authelia_plan_diff(name: str, old_text: str, new_text: str) -> str:
    """Diff para mostrar antes de gravar a configuração do Authelia no servidor."""
    import difflib

    lines = difflib.unified_diff(
        old_text.splitlines(keepends=True), new_text.splitlines(keepends=True),
        fromfile=f"atual/{name}", tofile=f"novo/{name}",
    )
    return "".join(lines)


def env_from_config(cfg: dict) -> dict:
    """Traduz a configuração do Postgres para as variáveis do infra/.env."""
    direct = cfg.get("exposure") == "direct"
    return {
        "DOMAIN": cfg.get("domain", ""),
        "LAN_IP": admin_sync.read_setting("LAN_IP") or host_net.lan_ip(),
        "CLOUDFLARE_TUNNEL_TOKEN": "" if direct else cfg.get("cloudflare_tunnel_token", ""),
        "ACME_EMAIL": cfg.get("acme_email", "") if direct else "",
        "TRAEFIK_ENTRYPOINT": "websecure" if direct else "web",
        "TRAEFIK_TLS": "true" if direct else "false",
        "TRAEFIK_CERTRESOLVER": "le",
        "GIT_REPO_URL": cfg.get("repo_url", ""),
        "GIT_BRANCH": cfg.get("branch", "") or "main",
        "GIT_USER_EMAIL": cfg.get("git_user_email", ""),
        "GITHUB_TOKEN": cfg.get("github_token", ""),
    }


def write_env(cfg: dict) -> None:
    admin_sync._update_env(env_from_config(cfg))


def clear_env() -> None:
    admin_sync._update_env({key: "" for key in WIZARD_KEYS})


def infra_dir() -> Path:
    infra = os.getenv("VERTICELAB_HOST_INFRA", "")
    if not infra or not (Path(infra) / "docker-compose.yml").is_file() or not (Path(infra) / ".env").is_file():
        raise RuntimeError("docker-compose.yml ou .env não encontrado no infra")
    return Path(infra)


SSO_OVERLAY = "docker-compose.sso.yml"
DOMAIN_PLACEHOLDER = "seudominio.com"


def sso_overlay(domain: str, sso_on: bool, authelia_on: bool | None, secret: str) -> list[str]:
    """Rota do painel pelo domínio só existe com SSO ligado, domínio real, Authelia confirmado na cadeia e
    segredo gerado. Em qualquer outro caso, a lista volta vazia e o compose fica como antes."""
    if not (sso_on and domain and domain != DOMAIN_PLACEHOLDER and authelia_on is True and secret):
        return []
    return [SSO_OVERLAY]


def compose_overlays() -> list[str]:
    """Complementos do compose para o modo salvo: só por IP (sem domínio), domínio direto ou túnel."""
    if not admin_sync.read_setting("DOMAIN"):
        return ["docker-compose.local.yml"]
    if admin_sync.read_setting("TRAEFIK_ENTRYPOINT") == "websecure":
        return ["docker-compose.direct.yml"]
    return []


def _authelia_on() -> bool | None:
    """True só se um container ligado cria o middleware authelia. None se não deu para saber."""
    try:
        import app_options

        return app_options.creates_authelia(c.labels for c in docker.from_env().containers.list())
    except Exception:
        return None


def panel_routes_overlay() -> list[str]:
    """Overlay das rotas extras do painel [C18], regenerado da configuração persistida.
    Sem extras (ou sem domínio), volta vazio e o compose fica como antes."""
    try:
        domain = admin_sync.read_setting("DOMAIN") or ""
        extras = panel_routes.parse_extras(admin_sync.read_setting(panel_routes.ENV_KEY), domain)
        return [panel_routes.OVERLAY] if panel_routes.write_overlay(infra_dir(), domain, extras) else []
    except Exception:
        return []


def compose_cmd(*args: str) -> list[str]:
    """docker compose com os arquivos do modo salvo no .env: túnel, direto ou só por IP (sem domínio)."""
    infra = infra_dir()
    files = ["-f", str(infra / "docker-compose.yml")]
    for nome in panel_routes_overlay():
        files += ["-f", str(infra / nome)]
    for nome in compose_overlays():
        files += ["-f", str(infra / nome)]
    # Rota do painel pelo domínio: só com SSO ligado, domínio real, Authelia na cadeia e segredo.
    for nome in sso_overlay(
        domain=admin_sync.read_setting("DOMAIN") or "",
        sso_on=admin_sync.read_setting("VERTICELAB_SSO") == "1",
        authelia_on=_authelia_on(),
        secret=admin_sync.read_setting("VERTICELAB_PROXY_SECRET") or "",
    ):
        files += ["-f", str(infra / nome)]
    return ["docker", "compose", *files, "--env-file", str(infra / ".env"), "--profile", "deps", *args]


def compose_env() -> dict:
    """Ambiente mínimo para o Compose.

    As variáveis do processo têm prioridade sobre o --env-file, e o painel carrega
    no ambiente os valores de quando subiu (DOMAIN, GIT_REPO_URL etc.).
    """
    keep = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")
    return {key: os.environ[key] for key in keep if key in os.environ}


def run_compose(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(compose_cmd(*args), env=compose_env(), capture_output=True, text=True, timeout=600)


def recreate_ui() -> None:
    """Recria o painel a partir de um container auxiliar.

    O Compose não pode rodar dentro do próprio painel: ao parar o container ele morre
    no meio da troca e o painel fica fora do ar. O auxiliar usa a mesma imagem.
    """
    client = docker.from_env()
    image = client.containers.get(UI_CONTAINER).attrs["Config"]["Image"]
    try:
        client.containers.get(HELPER_CONTAINER).remove(force=True)
    except docker.errors.NotFound:
        pass
    infra = str(infra_dir())
    cmd = compose_cmd("up", "-d", "--no-build", "--force-recreate", "--no-deps", UI_CONTAINER)
    client.containers.run(
        image,
        # A espera deixa a resposta HTTP sair antes de o painel parar.
        command=["sh", "-c", 'sleep 2; exec "$@"', "sh", *cmd],
        name=HELPER_CONTAINER,
        detach=True,
        auto_remove=True,
        network_mode="none",
        volumes={
            "/var/run/docker.sock": {"bind": "/var/run/docker.sock", "mode": "ro"},
            infra: {"bind": infra, "mode": "ro"},
        },
    )


def remove_container(name: str) -> None:
    """Remove um serviço que a configuração atual não usa mais e que sobrou de uma anterior."""
    try:
        docker.from_env().containers.get(name).remove(force=True)
    except docker.errors.NotFound:
        pass


def close_traefik_dashboard() -> bool:
    """Recria o Traefik de instalações em que traefik.<domínio> abria sem login. Diz se recriou.

    O install.sh recria só o painel: sem isto, a rota antiga continuaria no ar.
    """
    try:
        container = docker.from_env().containers.get(TRAEFIK_CONTAINER)
    except docker.errors.NotFound:
        return False
    if "Host(" not in container.labels.get("traefik.http.routers.traefik.rule", ""):
        return False
    result = run_compose("up", "-d", "--force-recreate", "--no-deps", "traefik")
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "").strip()[-300:] or "o docker compose falhou")
    return True


SERVICE_LABELS = {
    "traefik": "Traefik",
    "cloudflared": "Cloudflare Tunnel",
    "komodo-mongo": "Banco do Komodo",
    "komodo-core": "Komodo",
    "komodo-periphery": "Agente do Komodo",
    "kopia": "Kopia",
}
# Porta que precisa aceitar conexão, na rede Docker que o painel também usa.
SERVICE_PORTS = {"traefik": 80, "komodo-core": 9120, "komodo-periphery": 8120, "kopia": 51515}
STABLE_SECONDS = 5


def _port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=2):
            return True
    except OSError:
        return False


def service_state(client: docker.DockerClient, name: str) -> str:
    """Estado de um serviço: waiting (sem container), starting, failing (reinicia ou parou) ou ready."""
    container_name = f"verticelab-{name}"
    try:
        attrs = client.containers.get(container_name).attrs
    except docker.errors.NotFound:
        return "waiting"
    state = attrs["State"]
    if state["Status"] in ("restarting", "exited", "dead"):
        return "failing"
    if state["Status"] != "running":
        return "starting"
    # Um container que cai logo após iniciar aparece como running por instantes.
    started = datetime.fromisoformat(re.sub(r"(\.\d{1,6})\d*", r"\1", state["StartedAt"]).replace("Z", "+00:00"))
    if (datetime.now(timezone.utc) - started).total_seconds() < STABLE_SECONDS:
        return "starting"
    if name == "cloudflared":
        return "ready" if _tunnel_connections() else "starting"
    port = SERVICE_PORTS.get(name)
    return "ready" if port is None or _port_open(container_name, port) else "starting"


def service_states(names: list[str]) -> list[dict]:
    client = docker.from_env()
    return [{"name": n, "label": SERVICE_LABELS.get(n, n), "state": service_state(client, n)} for n in names]


def wait_services(names: list[str], seconds: float = 120.0) -> list[dict]:
    """Espera todos os serviços responderem. Devolve os que não ficaram prontos no prazo."""
    deadline = time.monotonic() + seconds
    while True:
        pending = [s for s in service_states(names) if s["state"] != "ready"]
        if not pending or time.monotonic() > deadline:
            return pending
        time.sleep(2)


# Mensagens do cloudflared que explicam a falta de conexão. Vale a mais recente.
_TUNNEL_LOGS = re.compile(
    r"(?P<rejected>Unauthorized|token is not valid)"
    r"|(?P<network>edge discovery: error|Could not lookup srv|failed to dial|Unable to establish connection)",
    re.IGNORECASE,
)


def _tunnel_connections() -> int:
    """Conexões abertas com a Cloudflare agora, segundo o próprio cloudflared."""
    try:
        r = httpx.get(f"http://{CLOUDFLARED_CONTAINER}:{TUNNEL_METRICS_PORT}/ready", timeout=2.0, trust_env=False)
        return int(r.json().get("readyConnections") or 0)
    except (httpx.HTTPError, ValueError, AttributeError):
        return 0


def tunnel_state() -> str:
    """Estado do túnel: off (sem container), connected, rejected (token recusado), network (sem saída) ou connecting."""
    try:
        container = docker.from_env().containers.get(CLOUDFLARED_CONTAINER)
    except docker.errors.NotFound:
        return "off"
    if container.status == "running" and _tunnel_connections():
        return "connected"
    logs = container.logs(tail=200).decode("utf-8", "replace")
    reasons = [match.lastgroup for match in _TUNNEL_LOGS.finditer(logs)]
    return reasons[-1] if reasons else "connecting"


def wait_tunnel(seconds: float = 20.0) -> str:
    """Espera o túnel conectar. No fim do prazo, devolve o estado em que ele ficou.

    Uma recusa logo no início pode ser passageira: a Cloudflare leva alguns segundos para
    reconhecer um túnel recém-criado, e o cloudflared tenta de novo sozinho.
    """
    deadline = time.monotonic() + seconds
    while (state := tunnel_state()) != "connected" and time.monotonic() < deadline:
        time.sleep(1)
    return state


def start_tunnel(token: str) -> None:
    """Sobe só o cloudflared, antes dos outros serviços: a Cloudflare espera a conexão para seguir."""
    infra_dir()
    admin_sync.write_setting("CLOUDFLARE_TUNNEL_TOKEN", token)
    # Recriado sempre: as mensagens de uma tentativa anterior não valem para esta.
    result = run_compose("up", "-d", "--no-deps", "--force-recreate", "cloudflared")
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "").strip()[-300:] or "o docker compose falhou")


def stop_tunnel() -> None:
    admin_sync.write_setting("CLOUDFLARE_TUNNEL_TOKEN", "")
    remove_container(CLOUDFLARED_CONTAINER)


def parse_tunnel_token(raw: str) -> str:
    """Valida o token do túnel (JSON em base64 com conta, túnel e segredo).

    Aceita também o comando inteiro copiado da Cloudflare: usa a última palavra.
    """
    parts = raw.split()
    if not parts:
        return ""
    token = parts[-1]
    try:
        data = json.loads(base64.b64decode(token + "=" * (-len(token) % 4), validate=True))
    except (binascii.Error, ValueError):
        data = None
    if not isinstance(data, dict) or not all(data.get(key) for key in ("a", "t", "s")):
        raise ValueError("Token do túnel inválido. Copie o token completo na página do túnel, na Cloudflare.")
    return token


TOKEN_WRITE_HELP = (
    "O token precisa poder gravar neste repositório. No GitHub, edite o token, confira se este repositório "
    "está selecionado e, em Repository permissions, deixe Contents como Read and write."
)


def can_push(url: str, token: str) -> bool | None:
    """Diz se o token pode gravar, sem enviar nada. None quando não dá para saber agora.

    É a primeira requisição de um git push: o servidor recusa ali quem só pode ler.
    """
    try:
        r = httpx.get(
            f"{url.rstrip('/')}/info/refs",
            params={"service": "git-receive-pack"},
            auth=("x-access-token", token),
            timeout=15.0,
            follow_redirects=True,
        )
    except httpx.HTTPError:
        return None
    if r.status_code == 200:
        return True
    return False if r.status_code in (401, 403, 404) else None


def check_repo(url: str, branch: str, token: str) -> str:
    """Consulta o repositório com o token. Devolve um aviso, ou vazio se estiver tudo certo.

    Levanta ValueError quando o servidor recusa um token informado. Falha de rede e
    repositório sem token viram aviso, para não travar o assistente.
    """
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
    if token:
        # Pelo ambiente, para o token não aparecer na linha de comando nem em erros do Git.
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update({
            "GIT_CONFIG_COUNT": "2",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
            "GIT_CONFIG_KEY_1": "credential.helper",
            "GIT_CONFIG_VALUE_1": "",
        })
    else:
        # Disable credential helper when no token is provided to prevent cached credentials from being used
        env.update({
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "credential.helper",
            "GIT_CONFIG_VALUE_0": "",
        })
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--heads", "--", url], env=env, capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.TimeoutExpired):
        return "Não foi possível consultar o repositório agora. Confira a URL e o token depois."
    if result.returncode != 0:
        refused = re.search(
            r"Authentication failed|could not read Username|not found|error: 40[134]|unable to read askpass", result.stderr, re.IGNORECASE
        )
        if not refused:
            return "Não foi possível consultar o repositório agora. Confira a URL e o token depois."
        if token:
            raise ValueError("O repositório não foi encontrado ou o token não tem acesso a ele. Confira a URL e o token.")
        return "O repositório não existe ou é privado. Sem token, o painel não consegue acessá-lo."
    write_warning = ""
    if token:
        writable = can_push(url, token)
        if writable is False:
            raise ValueError(f"O token lê o repositório, mas não pode publicar apps. {TOKEN_WRITE_HELP}")
        if writable is None:
            write_warning = "Não foi possível conferir se o token pode gravar no repositório."
    heads = {line.split("refs/heads/", 1)[1] for line in result.stdout.splitlines() if "refs/heads/" in line}
    if heads and branch not in heads:
        return f"A branch {branch} ainda não existe no repositório. Ela será criada na primeira publicação."
    if not token:
        return "Sem token, o painel lê o repositório público, mas não publica apps."
    return write_warning
