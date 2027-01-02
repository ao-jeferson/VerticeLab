"""Conferências de metadados do host e do painel. Só leitura: nada aqui troca permissão ou dono."""
from __future__ import annotations


from __future__ import annotations
import os
from pathlib import Path

import host_helper
import infra_apply


def _env_info() -> dict:
    caminho = Path(infra_apply.infra_dir()) / ".env"
    try:
        modo = os.stat(caminho).st_mode & 0o777
    except OSError:
        return {"caminho": str(caminho), "existe": False, "ok": False, "aviso": "arquivo não encontrado"}
    ok = modo & 0o077 == 0
    return {"caminho": str(caminho), "existe": True, "modo": oct(modo)[2:], "ok": ok,
            "aviso": "" if ok else "segredos legíveis por outros usuários: deveria ser 600"}


def _gravaveis_por_todos() -> list[str]:
    script = 'find "$1" "$2" -maxdepth 2 -perm -0002 2>/dev/null | head -50; exit 0'
    result = host_helper.run(
        ["sh", "-c", script, "sh", "/srv/stacks", "/srv/backups"],
        timeout=120,
        cap_add=("DAC_READ_SEARCH",),
        volumes={"/srv": {"bind": "/srv", "mode": "ro"}},
    )
    return [linha for linha in result.stdout.splitlines() if linha.strip()]


def conferencias() -> dict:
    env = _env_info()
    gravaveis = _gravaveis_por_todos()
    return {"env": env, "gravaveis_por_todos": gravaveis, "ok": env["ok"] and not gravaveis}
