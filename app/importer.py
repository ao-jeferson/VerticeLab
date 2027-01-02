"""Importa containers de outro servidor (CasaOS, Átrio ou Docker puro) como apps do VerticeLab.

A entrada é a saída de `docker inspect` (somente leitura: a origem não é parada nem alterada aqui).
Cada container vira um pedido igual ao da Loja (PublishRequest), com:
- senhas e chaves em opções secretas: vão para o Komodo, nunca para o Git;
- pastas de dados em /srv/stacks/<app>/<pasta>: o roteiro de cópia traz os dados antes do primeiro deploy.

A cópia dos dados roda pelo painel (run_transfer), num helper do Docker, antes de publicar o app.
Quem publica é o caminho normal (/api/publish). Sem dados, nada é copiado.
"""
from __future__ import annotations

import json
import math
import re
import shlex
from collections import Counter
from typing import Any, Optional

import app_data
import app_options

STACKS_DIR = app_data.STACKS_DIR
# Infraestrutura do próprio VerticeLab: nunca importada como app.
PANEL_CONTAINERS = {
    "verticelab", "verticelab-ui", "komodo", "komodo-core", "komodo-periphery", "komodo-mongo",
    "traefik", "cloudflared", "kopia",
}
# Variáveis que todo container recebe da imagem ou do Docker: não são configuração do app.
IMAGE_ENV = {"PATH", "HOSTNAME", "HOME", "TERM", "LANG", "LC_ALL"}
# Nome que sugere senha ou chave. Na dúvida, trata como segredo: o valor vai para o Komodo.
SECRET_RE = re.compile(r"PASS|SECRET|TOKEN|KEY|PRIVATE|CREDENTIAL|AUTH|API", re.IGNORECASE)
# Valores que o Komodo e o .env não aceitam: esses segredos precisam ser digitados no Komodo.
UNSAFE_SECRET = ("'", " #", "[[")
APP_CHARS_RE = re.compile(r"[^a-z0-9._-]+")
DOCKER_SOCKETS = ("/var/run/docker.sock", "/run/docker.sock")
RESTART_MAP = {"": "no", "no": "no", "always": "always", "unless-stopped": "unless-stopped", "on-failure": "on-failure"}


def parse(text: str) -> list[dict]:
    """Lê a lista do `docker inspect`. Levanta ValueError se não for essa saída."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Não é JSON do docker inspect: {exc.msg}") from None
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError("A saída precisa ser a lista do docker inspect")
    containers = [c for c in data if isinstance(c, dict) and str(c.get("Name", "")).strip("/")]
    if not containers:
        raise ValueError("Nenhum container encontrado na saída")
    return containers


def app_id_for(name: str) -> str:
    slug = APP_CHARS_RE.sub("-", name.lower()).strip("-.")
    return slug[:80] or "app"


def _folder_name(dest: str) -> str:
    return dest.strip("/").replace("/", "-") or "raiz"


def _env_list(config: dict) -> tuple[list[app_options.EnvVar], list[str]]:
    env, warnings = [], []
    for raw in config.get("Env") or []:
        key, sep, value = str(raw).partition("=")
        if not sep or key in IMAGE_ENV:
            continue
        secret = bool(SECRET_RE.search(key)) and value != ""
        if secret and any(bad in value for bad in UNSAFE_SECRET):
            warnings.append(f"A senha {key} tem aspas ou sequências que o Komodo não aceita: digite o valor no Komodo depois da importação.")
            value = ""  # em branco: o valor vem do Komodo, como se a pessoa tivesse deixado o campo vazio
        env.append(app_options.EnvVar(name=key, value=value, secret=secret))
    return env, warnings


def _published_ports(container: dict) -> tuple[list[tuple[int, int, str, str]], list[int]]:
    """({(porta do servidor, porta do container, protocolo, IP)}, portas só expostas)."""
    host = container.get("HostConfig") or {}
    config = container.get("Config") or {}
    published = []
    for key, binds in (host.get("PortBindings") or {}).items():
        cport, _, proto = key.partition("/")
        for bind in binds or []:
            if str(bind.get("HostPort") or "").isdigit():
                published.append((int(bind["HostPort"]), int(cport), proto or "tcp", bind.get("HostIp") or ""))
    exposed = []
    for key in (config.get("ExposedPorts") or {}):
        cport = key.partition("/")[0]
        if cport.isdigit():
            exposed.append(int(cport))
    return published, exposed


def _entry(container: dict, app_id: str, status: str, reason: str = "") -> dict:
    return {
        "source": container["Name"].strip("/"),
        "app_id": app_id,
        "image": (container.get("Config") or {}).get("Image", ""),
        "status": status,  # pronto: pode publicar | revisar: precisa de decisão | ignorado
        "reason": reason,
        "warnings": [],
        "data": [],  # {kind, from, to, container, dest}: origem na máquina antiga, destino aqui
        "publish": None,  # PublishRequest pronto para /api/publish
    }


def convert(container: dict, app_id: str) -> dict:
    """Um container vira uma entrada do plano. Não levanta erro por conteúdo: registra o motivo."""
    config = container.get("Config") or {}
    host = container.get("HostConfig") or {}
    labels = config.get("Labels") or {}
    entry = _entry(container, app_id, "pronto")
    warnings, problems = entry["warnings"], []

    if not config.get("Image"):
        return _entry(container, app_id, "revisar", "Sem imagem registrada no container")

    env, env_warnings = _env_list(config)
    warnings += env_warnings

    published, exposed = _published_ports(container)
    network_mode = host.get("NetworkMode") or "bridge"
    use_host_network = network_mode == "host"
    main_port, host_port, extra_ports = None, None, []
    if use_host_network:
        main_port = (exposed or [80])[0]
        if published:
            warnings.append("Rede do servidor: as portas do container são as próprias portas do servidor.")
    elif published:
        hp, cp, proto, ip = published[0]
        main_port, host_port = cp, (hp if not ip or ip == "0.0.0.0" else None)
        if ip and ip != "0.0.0.0":
            warnings.append(f"A porta {hp} estava presa ao IP {ip}: aqui ela abre em todos os endereços do servidor.")
        extra_ports = [
            app_options.Port(host=hp2, container=cp2, protocol="udp" if pr2 == "udp" else "tcp",
                             ip=ip2 if ip2 not in ("", "0.0.0.0") else "")
            for hp2, cp2, pr2, ip2 in published[1:]
        ]
    elif exposed:
        main_port = exposed[0]
    else:
        main_port = 80
        warnings.append("O container não publica porta: confira a porta interna do app antes de instalar.")

    host_folders, volumes = [], []
    for mount in container.get("Mounts") or []:
        dest = str(mount.get("Destination") or "")
        if not dest:
            continue
        volumes.append(dest)
        folder = f"{STACKS_DIR}/{app_id}/{_folder_name(dest)}"
        read_only = not mount.get("RW", True)
        if mount.get("Type") == "bind":
            source = str(mount.get("Source") or "")
            if source.startswith(DOCKER_SOCKETS) or source in DOCKER_SOCKETS:
                warnings.append("Controle do Docker: o app acessa o Docker da origem. Confirme se isso é necessário.")
            entry["data"].append({"kind": "bind", "from": source, "to": folder, "container": "", "dest": dest})
        elif mount.get("Type") == "volume":
            entry["data"].append({"kind": "volume", "from": mount.get("Name") or "", "to": folder,
                                  "container": entry["source"], "dest": dest})
        else:
            warnings.append(f"Montagem {dest} de tipo {mount.get('Type')} não é importada: copie à mão se precisar.")
            continue
        host_folders.append(app_options.HostFolder(host=folder, container=dest, read_only=read_only))

    if config.get("Entrypoint"):
        warnings.append("Entrypoint próprio: não é importado. Confira se o app sobe igual.")
    user = str(config.get("User") or "")
    if user not in ("", "0", "root"):
        warnings.append(f"Usuário fixo ({user}) não é importado: o app roda como o padrão da imagem.")
    if str(config.get("Image", "")).endswith(":latest") or ":" not in str(config.get("Image", "")):
        warnings.append("Imagem sem versão fixa (latest): a atualização pode mudar o app.")

    caps = [c.replace("CAP_", "") for c in host.get("CapAdd") or []]
    keep_caps = [c for c in caps if c in app_options.CAPABILITIES]
    if len(keep_caps) < len(caps):
        warnings.append("Algumas permissões do sistema não existem aqui e ficaram de fora.")

    devices = [
        app_options.Device(host=d.get("PathOnHost", ""), container=d.get("PathInContainer", ""))
        for d in host.get("Devices") or []
    ]
    memory = int(host.get("Memory") or 0)
    memory_mb = max(16, math.ceil(memory / 1048576)) if memory else None
    restart = RESTART_MAP.get(str((host.get("RestartPolicy") or {}).get("Name") or ""), "unless-stopped")
    command = shlex.join(str(a) for a in config.get("Cmd") or []) if config.get("Cmd") else ""

    options = app_options.Options(
        env=env,
        host_port=host_port,
        ports=extra_ports,
        host_folders=host_folders,
        network="host" if use_host_network else "proxy",
        restart=restart,
        memory_mb=memory_mb,
        command=command,
        devices=devices,
        capabilities=keep_caps,
        privileged=bool(host.get("Privileged")),
    )
    try:
        app_options.check(options)
    except ValueError as exc:
        problems.append(str(exc))

    if problems:
        entry["status"], entry["reason"] = "revisar", problems[0]
        entry["warnings"] = warnings + problems[1:]
        return entry

    entry["publish"] = {
        "app_id": app_id,
        "image": config.get("Image", ""),
        "port": main_port,
        "subdomain": app_id,
        "auth_mode": "auth",
        "env_vars": None,
        "volumes": list(dict.fromkeys(volumes)),
        "options": options.model_dump(),
    }
    entry["warnings"] = warnings
    return entry


def plan(containers: list[dict]) -> dict:
    """Plano da importação: uma entrada por container, com o motivo de cada decisão."""
    projects = Counter(
        ((c.get("Config") or {}).get("Labels") or {}).get("com.docker.compose.project", "") for c in containers
    )
    projects.pop("", None)
    taken: set[str] = set()
    entries = []
    for container in containers:
        name = container["Name"].strip("/")
        base = app_id_for(name)
        if name in PANEL_CONTAINERS:
            entries.append(_entry(container, base, "ignorado", "É do próprio VerticeLab: não é importado"))
            continue
        labels = ((container.get("Config") or {}).get("Labels") or {})
        project = labels.get("com.docker.compose.project", "")
        if project and projects[project] > 1:
            entry = _entry(container, base, "revisar",
                           f"Faz parte do projeto {project}, com {projects[project]} serviços: precisa de um compose revisado")
            entries.append(entry)
            taken.add(base)
            continue
        app_id, n = base, 2
        while app_id in taken:
            app_id, n = f"{base}-{n}", n + 1
        taken.add(app_id)
        entries.append(convert(container, app_id))
    counts = Counter(e["status"] for e in entries)
    return {
        "apps": entries,
        "resumo": {"prontos": counts["pronto"], "revisar": counts["revisar"], "ignorados": counts["ignorado"]},
    }


def public_view(result: dict) -> dict:
    """O plano sem as senhas: é o que a tela mostra."""
    import copy
    view = copy.deepcopy(result)
    for entry in view["apps"]:
        if entry.get("publish"):
            for env in entry["publish"]["options"]["env"]:
                if env["secret"] and env["value"]:
                    env["value"] = "••••"
    return view


TRANSFER_IMAGE = "alpine:3.20"
RUN_DIR = "/run/import"  # dentro do helper: chave, script e tudo que some depois da cópia


def transfer_script(entry: dict, source: str, port: int, stop_source: bool) -> str:
    """Script que copia os dados de um app da máquina antiga para /dest, dentro do helper.

    stop_source: para o container na origem antes de copiar (corte). Desligado, a origem não é tocada.
    """
    ssh = (f"ssh -p {port} -i {RUN_DIR}/key -o BatchMode=yes -o ConnectTimeout=10 "
           f"-o StrictHostKeyChecking=accept-new -o UserKnownHostsFile={RUN_DIR}/known_hosts")
    prefix = f"{STACKS_DIR}/{entry['app_id']}/"
    lines = [
        "set -eu",
        "apk add --no-cache openssh-client rsync tar >/dev/null",
        f"chmod 600 {RUN_DIR}/key",
        f"SSH={shlex.quote(ssh)}",
    ]
    if stop_source:
        lines.append(f"$SSH {shlex.quote(source)} {shlex.quote('docker stop ' + entry['source'])}")
    for item in entry["data"]:
        rel = item["to"][len(prefix):] if item["to"].startswith(prefix) else item["to"].rsplit("/", 1)[-1]
        dest = f"/dest/{rel}"
        lines.append(f"mkdir -p {shlex.quote(dest)}")
        if item["kind"] == "bind":
            origin = f"{source}:{item['from']}/"
            lines.append(f"rsync -a --numeric-ids -e {shlex.quote(ssh)} {shlex.quote(origin)} {shlex.quote(dest + '/')}")
        else:
            remote = f"docker cp {entry['source']}:{item['dest']}/. -"
            lines.append(f"$SSH {shlex.quote(source)} {shlex.quote(remote)} | tar -x -C {shlex.quote(dest)}")
    return "\n".join(lines) + "\n"


def run_transfer(client, entry: dict, source: str, port: int, key_text: str, stop_source: bool = False) -> str:
    """Copia os dados do app pelo helper do Docker, com a chave só dentro dele. Levanta ValueError se falhar."""
    import io
    import tarfile

    if not entry["data"]:
        return ""
    script = transfer_script(entry, source, port, stop_source)
    try:
        client.images.get(TRANSFER_IMAGE)
    except Exception:
        try:
            client.images.pull(TRANSFER_IMAGE)
        except Exception:
            raise ValueError(f"Não deu para baixar a imagem {TRANSFER_IMAGE} para copiar os dados") from None
    mounts = {f"{STACKS_DIR}/{entry['app_id']}": {"bind": "/dest", "mode": "rw"}}
    container = client.containers.create(TRANSFER_IMAGE, command=["sleep", "3600"], volumes=mounts,
                                         network_mode="bridge")
    try:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            folder = tarfile.TarInfo("run/import")
            folder.type, folder.mode = tarfile.DIRTYPE, 0o700
            tar.addfile(folder)
            for name, data, mode in (("key", key_text.encode(), 0o600),
                                     ("run.sh", script.encode(), 0o700),
                                     ("known_hosts", b"", 0o600)):
                info = tarfile.TarInfo(f"run/import/{name}")
                info.size, info.mode = len(data), mode
                tar.addfile(info, io.BytesIO(data))
        container.start()
        container.put_archive("/", buf.getvalue())
        code, out = container.exec_run(["sh", f"{RUN_DIR}/run.sh"])
        if code != 0:
            tail = (out or b"").decode("utf-8", "replace").strip().splitlines()[-3:]
            raise ValueError("A cópia dos dados falhou: " + " | ".join(tail))
        return "copiado"
    finally:
        try:
            container.remove(force=True)
        except Exception:
            pass



HOST_RE = re.compile(r"[A-Za-z0-9]([A-Za-z0-9.-]{0,252}[A-Za-z0-9])?")
USER_RE = re.compile(r"[a-z_][a-z0-9_-]{0,31}")
# Só leitura: lista os containers e mostra o docker inspect. Não para, não cria e não apaga nada.
REMOTE_INSPECT = 'ids=$(docker ps -aq); [ -n "$ids" ] && docker inspect $ids'


KNOWN_HOSTS = "/app/data/import_known_hosts"


def ssh_command(host: str, user: str, port: int, key: str) -> list[str]:
    """Comando ssh que lê os containers da máquina antiga. Levanta ValueError se algum dado não for válido."""
    if not HOST_RE.fullmatch(host.strip()):
        raise ValueError("Endereço do servidor inválido")
    if not USER_RE.fullmatch(user.strip()):
        raise ValueError("Usuário SSH inválido")
    if not 1 <= port <= 65535:
        raise ValueError("Porta SSH inválida")
    return [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=accept-new",
        "-o", f"UserKnownHostsFile={KNOWN_HOSTS}",
        "-p", str(port), "-i", key, f"{user.strip()}@{host.strip()}", REMOTE_INSPECT,
    ]


def read_ssh(host: str, user: str, port: int, key: str, run=None) -> list[dict]:
    """Lê os containers por SSH. `run` existe só para teste."""
    import subprocess
    cmd = ssh_command(host, user, port, key)
    try:
        proc = (run or subprocess.run)(cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise ValueError("A máquina antiga não respondeu em 60 segundos") from None
    if proc.returncode != 0:
        raise ValueError("Não deu para ler os containers pelo SSH: confira a chave, o usuário e se o docker está instalado")
    if not proc.stdout.strip():
        raise ValueError("A máquina antiga não tem containers")
    return parse(proc.stdout)


if __name__ == "__main__":  # python3 importer.py plan saida-do-docker-inspect.json
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Plano de importação a partir do docker inspect (somente leitura).")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_plan = sub.add_parser("plan", help="mostra o plano, sem senhas")
    p_plan.add_argument("arquivo")
    p_copy = sub.add_parser("copy", help="mostra o roteiro de cópia de um app")
    p_copy.add_argument("arquivo")
    p_copy.add_argument("app_id")
    p_copy.add_argument("origem", help="usuario@servidor-antigo")
    args = parser.parse_args()
    with open(args.arquivo, encoding="utf-8") as fh:
        found = plan(parse(fh.read()))
    if args.cmd == "plan":
        json.dump(public_view(found), sys.stdout, ensure_ascii=False, indent=2)
        print()
    else:
        entry = next((e for e in found["apps"] if e["app_id"] == args.app_id), None)
        if entry is None:
            sys.exit(f"App {args.app_id} não está no arquivo")
        sys.stdout.write(transfer_script(entry, args.origem, 22, False))
