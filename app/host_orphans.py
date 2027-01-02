"""Restos de apps removidos em /srv/stacks: pastas de dados e de compose sem app instalado.

Só lista. Nada aqui apaga: a remoção, quando existir, pede confirmação à parte.
"""

from __future__ import annotations
import docker

import host_helper
from app_removal import APP_ID_RE, RESERVED, STACKS_ROOT


def _instalados() -> set[str]:
    nomes: set[str] = set()
    for c in docker.from_env().containers.list(all=True):
        nomes.add(c.name.lower())
        projeto = (c.labels or {}).get("com.docker.compose.project")
        if projeto:
            nomes.add(projeto.lower())
    return nomes


def _lista_bruta() -> list[str]:
    script = 'du -sb -- "$1"/* "$1"/stacks/* 2>/dev/null; exit 0'
    result = host_helper.run(
        ["sh", "-c", script, "sh", STACKS_ROOT],
        timeout=120,
        cap_add=("DAC_READ_SEARCH",),
        volumes={STACKS_ROOT: {"bind": STACKS_ROOT, "mode": "ro"}},
    )
    return result.stdout.splitlines()


def orfaos() -> dict:
    instalados = _instalados()
    itens = []
    for linha in _lista_bruta():
        partes = linha.split("\t", 1)
        if len(partes) != 2 or not partes[0].isdigit():
            continue
        tamanho, caminho = int(partes[0]), partes[1]
        if caminho.startswith(f"{STACKS_ROOT}/stacks/"):
            tipo, nome = "compose", caminho.rsplit("/", 1)[-1]
        elif caminho.startswith(f"{STACKS_ROOT}/"):
            tipo, nome = "dados", caminho.rsplit("/", 1)[-1]
        else:
            continue
        if not APP_ID_RE.fullmatch(nome) or nome in RESERVED or nome.lower() in instalados:
            continue
        itens.append({"pasta": caminho, "nome": nome, "tipo": tipo, "tamanho": tamanho})
    itens.sort(key=lambda i: (-i["tamanho"], i["pasta"]))
    return {"itens": itens, "total": sum(i["tamanho"] for i in itens)}
