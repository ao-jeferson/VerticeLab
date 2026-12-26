"""Onde cada app guarda dados, e como isso vira pasta em /srv/stacks/<app> (docs/CRITERIOS.md)."""
import re
from pathlib import PurePosixPath

import yaml

STACKS_DIR = "/srv/stacks"
PATH_RE = re.compile(r"/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*")
FORBIDDEN = ("/proc", "/sys", "/dev", "/run", "/var/run")


def clean(paths: list[str]) -> list[str]:
    """Pastas de dentro do container, sem repetição. Levanta ValueError se alguma não servir."""
    out: list[str] = []
    for raw in paths:
        path = raw.strip().rstrip("/")
        blocked = any(path == f or path.startswith(f + "/") for f in FORBIDDEN)
        if not PATH_RE.fullmatch(path) or ".." in path.split("/") or blocked:
            raise ValueError(f"Pasta de dados inválida: {raw.strip() or '/'}")
        if path not in out:
            out.append(path)
    return out


def mounts(app_id: str, paths: list[str], current: dict[str, str] | None = None) -> dict[str, str]:
    """{pasta no container: pasta no servidor}. O que já estava montado continua no mesmo lugar."""
    result = dict(current or {})
    names = [PurePosixPath(p).name.lstrip(".") for p in paths]
    for path, name in zip(paths, names):
        if path in result:
            continue
        host = f"{STACKS_DIR}/{app_id}/{name}"
        if names.count(name) > 1 or host in result.values():
            host = f"{STACKS_DIR}/{app_id}/{path.strip('/').replace('/', '-')}"
        result[path] = host
    return result


def service_mounts(compose: str, service: str) -> dict[str, str]:
    try:
        cfg = ((yaml.safe_load(compose) or {}).get("services") or {}).get(service) or {}
        items = cfg.get("volumes") or []
    except (yaml.YAMLError, AttributeError):
        return {}
    found: dict[str, str] = {}
    for item in items:
        if isinstance(item, dict):
            source, target = item.get("source"), item.get("target")
        else:
            source, _, rest = str(item).partition(":")
            target = rest.split(":")[0]
        if source and target:
            found[str(target).rstrip("/")] = str(source)
    return found


def unsaved(paths: list[str], current: dict[str, str]) -> list[str]:
    """Pastas de dados que ficam só dentro do container e somem quando ele é recriado."""
    return [p for p in paths if not any(p == t or p.startswith(t + "/") for t in current)]


def version_risk(paths: list[str], current: dict[str, str], target: dict[str, str], in_use: bool) -> dict | None:
    """Risco de trocar o compose publicado por outro do histórico; None se os dados seguem no lugar.

    `lost`: só existem no container em uso e são apagados. `hidden`: estão no servidor, mas a outra
    versão não as monta, e o app abre sem elas.
    """
    lost = unsaved(paths, current) if in_use else []
    hidden = [p for p in unsaved(paths, target) if p not in unsaved(paths, current)]
    return {"lost": lost, "hidden": hidden} if lost or hidden else None


def copy_commands(app_id: str, missing: list[str], current: dict[str, str]) -> list[str]:
    """Passos para a pessoa copiar os dados antes de publicar de novo. O painel não executa isto."""
    target = mounts(app_id, missing, current)
    cmds = [f"sudo docker stop {app_id}"]
    for path in missing:
        cmds += [
            f"sudo mkdir -p {target[path]}",
            f"sudo docker cp -a {app_id}:{path}/. {target[path]}/",
        ]
    return cmds


def prepare(client, image: str, app_id: str, folders: list[str], user: str) -> None:
    """Cria as pastas do app e entrega as vazias ao usuário da imagem, que nem sempre é root.

    Pasta com conteúdo não é alterada. Usa um container auxiliar porque o painel não monta /srv/stacks.
    """
    prefix = f"{STACKS_DIR}/{app_id}/"
    names = [f[len(prefix):] for f in folders if f.startswith(prefix)]
    if not names or not user:
        return
    script = 'u=$1; shift; for d in "$@"; do mkdir -p "/app-data/$d"; [ -n "$(ls -A "/app-data/$d")" ] || chown "$u" "/app-data/$d"; done'
    client.containers.run(
        image, entrypoint=["sh", "-c", script, "sh", user, *names], command=[], user="0:0",
        remove=True, network_mode="none", volumes={prefix.rstrip("/"): {"bind": "/app-data", "mode": "rw"}},
    )
