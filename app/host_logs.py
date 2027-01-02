"""Tamanho dos logs do servidor (journald) e dos containers. Só mostra; nada aqui apaga ou gira logs."""

from __future__ import annotations
import docker

import host_helper

JOURNAL = "/var/log/journal"
CONTAINERS = "/var/lib/docker/containers"


def _tamanhos() -> list[str]:
    # Só leitura: o container auxiliar não tem escrita nem rede.
    script = (
        f'du -sb -- "{JOURNAL}" 2>/dev/null; '
        f'find "{CONTAINERS}" -mindepth 2 -maxdepth 2 -name "*-json.log" -printf "%s\\t%f\\n" 2>/dev/null; exit 0'
    )
    result = host_helper.run(
        ["sh", "-c", script],
        timeout=120,
        cap_add=("DAC_READ_SEARCH",),
        volumes={
            JOURNAL: {"bind": JOURNAL, "mode": "ro"},
            CONTAINERS: {"bind": CONTAINERS, "mode": "ro"},
        },
    )
    return result.stdout.splitlines()


def _nomes_por_id() -> dict[str, str]:
    try:
        return {c.id: c.name for c in docker.from_env().containers.list(all=True)}
    except Exception:
        return {}


def tamanhos() -> dict:
    journal = 0
    containers = []
    nomes = _nomes_por_id()
    for linha in _tamanhos():
        partes = linha.split("\t")
        if len(partes) != 2 or not partes[0].isdigit():
            continue
        tamanho, alvo = int(partes[0]), partes[1]
        if alvo == JOURNAL:
            journal = tamanho
        elif alvo.endswith("-json.log"):
            ident = alvo[: -len("-json.log")]
            nome = nomes.get(ident, ident[:12])
            containers.append({"nome": nome.lstrip("/"), "tamanho": tamanho})
    containers.sort(key=lambda c: -c["tamanho"])
    return {
        "journal": journal,
        "containers": containers[:15],
        "total_containers": sum(c["tamanho"] for c in containers),
    }
