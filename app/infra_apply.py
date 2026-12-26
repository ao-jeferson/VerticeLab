"""Aplica a configuração do assistente na infra: grava o infra/.env e roda o docker compose.

O infra/.env é a fonte única lida pelo Compose. O Postgres guarda o que o assistente
coletou; ao concluir, os valores vão para o .env e o painel é recriado para lê-los.
"""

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

UI_CONTAINER = "verticelab-ui"
CLOUDFLARED_CONTAINER = "verticelab-cloudflared"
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


def compose_cmd(*args: str) -> list[str]:
    """docker compose com os arquivos do modo salvo no .env: túnel, direto ou só por IP (sem domínio)."""
    infra = infra_dir()
    files = ["-f", str(infra / "docker-compose.yml")]
    if not admin_sync.read_setting("DOMAIN"):
        files += ["-f", str(infra / "docker-compose.local.yml")]
    elif admin_sync.read_setting("TRAEFIK_ENTRYPOINT") == "websecure":
        files += ["-f", str(infra / "docker-compose.direct.yml")]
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


def cloudflared_rejected(seconds: float = 8.0) -> bool:
    """Acompanha o cloudflared por alguns segundos e diz se o token foi recusado."""
    client = docker.from_env()
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        container = client.containers.get(CLOUDFLARED_CONTAINER)
        logs = container.logs(tail=40).decode("utf-8", "replace")
        if container.status in ("restarting", "exited") or container.attrs.get("RestartCount", 0) > 0:
            return True
        if re.search(r"Unauthorized|token is not valid", logs, re.IGNORECASE):
            return True
        if "Registered tunnel connection" in logs:
            return False
        time.sleep(1)
    return False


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
        raise ValueError("Token do túnel inválido. Copie o token completo no painel Zero Trust da Cloudflare.")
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
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {basic}",
        })
    try:
        result = subprocess.run(
            ["git", "ls-remote", "--heads", "--", url], env=env, capture_output=True, text=True, timeout=20
        )
    except (OSError, subprocess.TimeoutExpired):
        return "Não foi possível consultar o repositório agora. Confira a URL e o token depois."
    if result.returncode != 0:
        refused = re.search(
            r"Authentication failed|could not read Username|not found|error: 40[134]", result.stderr, re.IGNORECASE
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
