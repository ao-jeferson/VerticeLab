"""Limpa o que um app removido deixa no servidor: pastas, por um container auxiliar de vida curta, e volumes."""

from __future__ import annotations
import re
from pathlib import PurePosixPath

import docker

import host_helper

STACKS_ROOT = "/srv/stacks"
APP_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")
ANONYMOUS_VOLUME_RE = re.compile(r"[0-9a-f]{64}")
# Pastas da plataforma dentro de /srv/stacks: Komodo (banco e periphery) e Kopia.
RESERVED = {"komodo", "kopia", "stacks", "repos", "builds", "compose", "ssl", "keys"}


def data_dir(app_id: str) -> str:
    """Pasta de dados do app. Levanta ValueError se o nome não for de app ou for da plataforma."""
    if not APP_ID_RE.fullmatch(app_id) or app_id in RESERVED:
        raise ValueError(f"A pasta {app_id} pertence à plataforma e não é apagada pelo painel.")
    return str(PurePosixPath(STACKS_ROOT) / app_id)


def _run(argv: list[str]) -> str:
    result = host_helper.run(
        argv,
        timeout=300,
        cap_add=("DAC_OVERRIDE", "FOWNER"),
        volumes={STACKS_ROOT: {"bind": STACKS_ROOT, "mode": "rw"}},
    )
    if result.code != 0:
        raise RuntimeError(result.stderr.strip()[-300:] or f"{argv[0]} saiu com {result.code}")
    return result.stdout


def stack_dir(app_id: str) -> str:
    """Pasta em que o Komodo grava o compose e o .env do Stack. O Komodo não a apaga com o Stack."""
    data_dir(app_id)
    return str(PurePosixPath(STACKS_ROOT) / "stacks" / app_id)


def clean_stack_dir(app_id: str) -> list[str]:
    """Apaga o compose e o .env gravados pelo Komodo. Devolve as pastas do app que ainda têm dados.

    Outros arquivos da pasta do Komodo ficam: um compose com caminho relativo (./dados) grava ali.
    """
    script = (
        'rm -f -- "$1/compose.yaml" "$1/.env"; rmdir -- "$1" 2>/dev/null; [ -e "$1/.env" ] && exit 1; '
        'for d in "$2" "$1"; do [ -n "$(ls -A -- "$d" 2>/dev/null)" ] && echo "$d"; done; exit 0'
    )
    return _run(["sh", "-c", script, "sh", stack_dir(app_id), data_dir(app_id)]).split()


def app_volumes(app_id: str) -> set[str]:
    """Volumes do Docker que pertencem só ao app: os do projeto do compose e os anônimos dos containers dele.

    Consulte antes de remover os containers: depois não há como ligar um volume anônimo ao app.
    """
    client = docker.from_env()
    label = {"label": f"com.docker.compose.project={app_id}"}
    names = {v.name for v in client.volumes.list(filters=label)}
    for container in client.containers.list(all=True, filters=label):
        for mount in container.attrs.get("Mounts") or []:
            if mount.get("Type") == "volume" and ANONYMOUS_VOLUME_RE.fullmatch(mount.get("Name") or ""):
                names.add(mount["Name"])
    return names


def delete_data(app_id: str, volumes: set[str] = frozenset()) -> None:
    _run(["rm", "-rf", "--one-file-system", "--", data_dir(app_id), stack_dir(app_id)])
    client = docker.from_env() if volumes else None
    for name in sorted(volumes):
        try:
            # Sem force: um volume em uso por outro container não é apagado.
            client.volumes.get(name).remove()
        except docker.errors.NotFound:
            pass
