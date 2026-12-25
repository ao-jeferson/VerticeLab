"""Apaga a pasta de dados de um app removido, por um container auxiliar de vida curta."""

import re
from pathlib import PurePosixPath

import host_helper

STACKS_ROOT = "/srv/stacks"
APP_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,80}")
# Pastas da plataforma dentro de /srv/stacks: Komodo (banco e periphery) e Kopia.
RESERVED = {"komodo", "kopia", "stacks", "repos", "builds", "compose", "ssl", "keys"}


def data_dir(app_id: str) -> str:
    """Pasta de dados do app. Levanta ValueError se o nome não for de app ou for da plataforma."""
    if not APP_ID_RE.fullmatch(app_id) or app_id in RESERVED:
        raise ValueError(f"A pasta {app_id} pertence à plataforma e não é apagada pelo painel.")
    return str(PurePosixPath(STACKS_ROOT) / app_id)


def delete_data(app_id: str) -> None:
    path = data_dir(app_id)
    result = host_helper.run(
        ["rm", "-rf", "--one-file-system", "--", path],
        timeout=300,
        cap_add=("DAC_OVERRIDE", "FOWNER"),
        volumes={STACKS_ROOT: {"bind": STACKS_ROOT, "mode": "rw"}},
    )
    if result.code != 0:
        raise RuntimeError(result.stderr.strip()[-300:] or f"rm saiu com {result.code}")
