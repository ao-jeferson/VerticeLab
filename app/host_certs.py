"""Certificados do Traefik e portas abertas no host. Só leitura: nada aqui altera o servidor.

Os certificados vêm do acme.json que o Traefik guarda em infra/traefik/letsencrypt. Só leitura:
a chave privada que está no arquivo nunca sai daqui, e a resposta traz só domínios e datas.
"""

import base64
import datetime
import json
import os
from pathlib import Path

from cryptography import x509

import host_net


def acme_file() -> Path:
    infra = os.getenv("VERTICELAB_HOST_INFRA", "")
    return Path(infra) / "traefik" / "letsencrypt" / "acme.json" if infra else Path("/nonexistent")


def _not_after(pem: bytes) -> datetime.datetime | None:
    try:
        return x509.load_pem_x509_certificate(pem).not_valid_after_utc
    except ValueError:
        return None


def certificados(agora: datetime.datetime | None = None) -> dict:
    agora = agora or datetime.datetime.now(datetime.timezone.utc)
    arquivo = acme_file()
    try:
        dados = json.loads(arquivo.read_text())
    except (OSError, ValueError):
        return {"arquivo": False, "itens": []}
    itens = []
    for resolvedor in dados.values() if isinstance(dados, dict) else []:
        if not isinstance(resolvedor, dict):
            continue
        for item in resolvedor.get("Certificates") or []:
            dominio = item.get("domain") or {}
            nomes = [dominio.get("main", "")] + list(dominio.get("sans") or [])
            try:
                pem = base64.b64decode(item.get("certificate") or "")
            except ValueError:
                continue
            fim = _not_after(pem)
            if not fim or not any(nomes):
                continue
            itens.append({
                "dominios": [n for n in nomes if n],
                "valido_ate": fim.isoformat(timespec="seconds"),
                "dias_restantes": (fim - agora).days,
            })
    itens.sort(key=lambda c: c["dias_restantes"])
    return {"arquivo": True, "itens": itens}


def portas() -> list[int]:
    return sorted(host_net.listening_ports())


def donos_das_portas(escuta: set[int], publicadas: dict[int, str]) -> list[dict]:
    """Cada porta em escuta com quem a usa: o nome do container que a publica, ou 'sistema'.

    `publicadas`: porta do host -> nome do container. Função pura, para testar sem Docker.
    """
    return [{"porta": p, "dono": publicadas.get(p, "sistema")} for p in sorted(escuta)]


def publicadas_por_container() -> dict[int, str]:
    """Portas do host publicadas por containers, lidas do Docker. Vazio se o Docker não responder."""
    try:
        import docker

        donos: dict[int, str] = {}
        for c in docker.from_env().containers.list(all=True):
            for bindings in (c.ports or {}).values():
                for b in bindings or []:
                    if b.get("HostPort", "").isdigit():
                        donos.setdefault(int(b["HostPort"]), c.name.lstrip("/"))
        return donos
    except Exception:
        return {}


def estado() -> dict:
    escuta = host_net.listening_ports()
    return {
        "certificados": certificados(),
        "portas": sorted(escuta),
        "donos": donos_das_portas(escuta, publicadas_por_container()),
    }
