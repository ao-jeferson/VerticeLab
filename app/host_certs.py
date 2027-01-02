"""Certificados do Traefik e portas abertas no host. Só leitura: nada aqui altera o servidor.

Os certificados vêm do acme.json que o Traefik guarda em infra/traefik/letsencrypt. Só leitura:
a chave privada que está no arquivo nunca sai daqui, e a resposta traz só domínios e datas.
"""
from __future__ import annotations


from __future__ import annotations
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


# Serviço que costuma usar a porta. É só pista secundária na tela: nunca vira
# o dono da porta, porque qualquer processo pode escutar em qualquer porta.
SERVICOS_CONHECIDOS = {
    (22, "tcp"): "SSH",
    (53, "tcp"): "DNS", (53, "udp"): "DNS",
    (80, "tcp"): "HTTP",
    (139, "tcp"): "NetBIOS/SMB",
    (443, "tcp"): "HTTPS",
    (445, "tcp"): "SMB",
    (631, "tcp"): "CUPS (impressão)", (631, "udp"): "CUPS (impressão)",
    (1883, "tcp"): "MQTT",
    (3389, "tcp"): "RDP",
    (3702, "udp"): "WS-Discovery",
    (5353, "udp"): "mDNS",
    (5355, "tcp"): "LLMNR", (5355, "udp"): "LLMNR",
    (5432, "tcp"): "PostgreSQL",
    (6379, "tcp"): "Redis",
    (8080, "tcp"): "HTTP (alternativo)",
    (9100, "tcp"): "Impressão (JetDirect)",
    (11434, "tcp"): "Ollama",
    (27017, "tcp"): "MongoDB",
}


def exposicao(endereco: str) -> str:
    """Onde a porta escuta: 'todas' as interfaces, só 'local' ou um 'endereco' específico."""
    if endereco in ("0.0.0.0", "::", ""):
        return "todas"
    if endereco in ("127.0.0.1", "::1") or endereco.startswith("127."):
        return "local"
    return "endereco"


def identificar(sockets: list[dict], publicadas: dict, processos: dict,
                containers_por_id: dict | None = None) -> list[dict]:
    """Cada socket em escuta com o dono identificado pela evidência disponível. Pura, testável.

    Ordem da evidência: porta publicada por container no Docker; processo dono
    do socket lido do /proc do host (se ele roda num container, o container
    entra junto); sem evidência, dono vazio e a tela diz "não identificado".
    `publicadas`: (porta, protocolo) -> {container, porta_interna}.
    `processos`: inode -> {processo, pid, container_id}.
    """
    containers_por_id = containers_por_id or {}
    itens = []
    for s in sockets:
        publicada = publicadas.get((s["porta"], s["protocolo"]))
        processo = processos.get(str(s.get("inode") or ""), {})
        container = ""
        dono_tipo = ""
        fonte = ""
        if publicada:
            container = publicada["container"]
            dono_tipo = "container"
            fonte = "docker"
        elif processo.get("processo"):
            dono_tipo = "processo"
            fonte = "proc"
            container = containers_por_id.get(processo.get("container_id") or "", "")
        itens.append({
            "porta": s["porta"],
            "protocolo": s["protocolo"],
            "endereco": s["endereco"],
            "exposicao": exposicao(s["endereco"]),
            "dono_tipo": dono_tipo,
            "container": container,
            "porta_interna": publicada["porta_interna"] if publicada else None,
            "processo": processo.get("processo", ""),
            "pid": processo.get("pid"),
            "servico_conhecido": SERVICOS_CONHECIDOS.get((s["porta"], s["protocolo"]), ""),
            "fonte": fonte,
        })
    return sorted(itens, key=lambda i: (i["porta"], i["protocolo"], i["endereco"]))


def donos_das_portas(escuta: set[int], publicadas: dict[int, str]) -> list[dict]:
    """Compatibilidade: porta -> container que a publica, ou vazio sem evidência.

    Antes o vazio virava o rótulo genérico 'sistema', que escondia SSH, SMB e
    todo o resto atrás da mesma palavra. Quem mostra é a lista detalhada.
    """
    return [{"porta": p, "dono": publicadas.get(p, "")} for p in sorted(escuta)]


def _docker():
    import docker

    return docker.from_env()


def publicadas_por_container(client=None) -> tuple[dict, dict]:
    """Portas publicadas por containers em execução e mapa id -> nome.

    Devolve ({(porta, protocolo): {container, porta_interna}}, {id: nome}).
    Vazio se o Docker não responder. Container parado não escuta: fora da lista.
    """
    try:
        client = client or _docker()
        publicadas: dict = {}
        por_id: dict = {}
        for c in client.containers.list(all=True):
            nome = c.name.lstrip("/")
            por_id[c.id] = nome
            if getattr(c, "status", "") != "running":
                continue
            for chave, bindings in (c.ports or {}).items():
                interna, _, protocolo = chave.partition("/")
                for b in bindings or []:
                    if str(b.get("HostPort", "")).isdigit():
                        publicadas.setdefault((int(b["HostPort"]), protocolo or "tcp"), {
                            "container": nome,
                            "porta_interna": int(interna) if interna.isdigit() else None,
                        })
        return publicadas, por_id
    except Exception:
        return {}, {}


def estado() -> dict:
    sockets = host_net.listening_sockets()
    publicadas, por_id = publicadas_por_container()
    processos = host_net.socket_owners({s["inode"] for s in sockets})
    escuta = identificar(sockets, publicadas, processos, por_id)
    tcp = {s["porta"] for s in sockets if s["protocolo"] == "tcp"}
    return {
        "certificados": certificados(),
        "portas": sorted(tcp),
        "donos": donos_das_portas(
            tcp, {porta: dados["container"] for (porta, _), dados in publicadas.items()}),
        "escuta": escuta,
    }
