"""Diagrama de rede e de dispositivos: lista validada e posições para desenhar.

Os dispositivos são cadastrados pelo administrador (o painel não enxerga modem, roteador
nem placa de desenvolvimento). Cada um aponta para o dispositivo de que depende: o modem
fica na internet, o roteador no modem, o computador no roteador. Quem não aponta para
ninguém fica no topo.
"""
from __future__ import annotations


from __future__ import annotations
import ipaddress
import json
import re
import uuid

KINDS = {
    "internet": "Internet",
    "modem": "Modem",
    "router": "Roteador",
    "switch": "Switch",
    "wifi": "Wi-Fi",
    "server": "Servidor",
    "computer": "Computador",
    "vm": "VM",
    "container": "Container",
    "devboard": "Placa de desenvolvimento",
    "other": "Outro",
}

MAX_DEVICES = 60
MAX_NAME = 40
MAX_NOTE = 120
MAX_GROUP = 20
MAX_PORT = 96
MAX_COORD = 5000
SPEEDS = ("", "100M", "1G", "2.5G", "10G")
_ID = re.compile(r"^[a-z0-9]{6,32}$")


class DiagramError(ValueError):
    """Dados que o administrador enviou e que não formam um diagrama válido."""


def _clean_text(value, limit: int, field: str) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > limit:
        raise DiagramError(f"{field} passa de {limit} caracteres.")
    return text


def _clean_ip(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return str(ipaddress.ip_address(text))
    except ValueError:
        raise DiagramError(f"IP inválido: {text}.") from None


def _clean_speed(value) -> str:
    text = str(value or "").strip()
    if text not in SPEEDS:
        raise DiagramError(f"Velocidade desconhecida: {text}.")
    return text


def _clean_coord(value) -> float | None:
    """Posição guardada quando o administrador arrasta o aparelho; vazia = posição automática."""
    if value in (None, ""):
        return None
    try:
        coord = float(value)
    except (TypeError, ValueError):
        raise DiagramError("Posição precisa ser um número.") from None
    if not -MAX_COORD <= coord <= MAX_COORD:
        raise DiagramError("Posição fora da área do mapa.")
    return round(coord, 1)


def _clean_port(value) -> int | None:
    """Porta do switch onde o aparelho está ligado; vazio quando não se sabe."""
    if value in (None, ""):
        return None
    try:
        port = int(value)
    except (TypeError, ValueError):
        raise DiagramError("Porta precisa ser um número.") from None
    if not 1 <= port <= MAX_PORT:
        raise DiagramError(f"Porta fora do intervalo (1 a {MAX_PORT}).")
    return port


def validate(devices) -> list[dict]:
    """Confere a lista inteira e devolve só os campos conhecidos, com texto limpo."""
    if not isinstance(devices, list):
        raise DiagramError("A lista de dispositivos precisa ser uma lista.")
    if len(devices) > MAX_DEVICES:
        raise DiagramError(f"O diagrama aceita no máximo {MAX_DEVICES} dispositivos.")

    clean = []
    seen = set()
    for raw in devices:
        if not isinstance(raw, dict):
            raise DiagramError("Cada dispositivo precisa ser um objeto.")
        dev_id = str(raw.get("id") or uuid.uuid4().hex[:12])
        if not _ID.match(dev_id):
            raise DiagramError("Identificador de dispositivo inválido.")
        if dev_id in seen:
            raise DiagramError("Dois dispositivos com o mesmo identificador.")
        seen.add(dev_id)

        name = _clean_text(raw.get("name"), MAX_NAME, "Nome")
        if not name:
            raise DiagramError("Todo dispositivo precisa de nome.")
        kind = str(raw.get("kind") or "other")
        if kind not in KINDS:
            raise DiagramError(f"Tipo desconhecido: {kind}.")
        clean.append({
            "id": dev_id,
            "name": name,
            "kind": kind,
            "ip": _clean_ip(raw.get("ip")),
            "parent": str(raw.get("parent") or ""),
            "note": _clean_text(raw.get("note"), MAX_NOTE, "Observação"),
            "group": _clean_text(raw.get("group"), MAX_GROUP, "Grupo"),
            "speed": _clean_speed(raw.get("speed")),
            "port": _clean_port(raw.get("port")),
            "trunk": bool(raw.get("trunk")),
            "x": _clean_coord(raw.get("x")),
            "y": _clean_coord(raw.get("y")),
        })

    parents = {d["id"]: d["parent"] for d in clean}
    for dev_id, parent in parents.items():
        if parent and parent not in parents:
            raise DiagramError("Um dispositivo aponta para outro que não existe.")
        if parent == dev_id:
            raise DiagramError("Um dispositivo não pode depender de si mesmo.")
    for dev_id in parents:
        walk = dev_id
        for _ in range(len(parents)):
            if not parents[walk]:
                break
            walk = parents[walk]
        else:
            raise DiagramError("Há um ciclo: dois dispositivos dependem um do outro.")
    return clean


def load(raw: str | None) -> list[dict]:
    """Lê o JSON guardado; se estiver quebrado, o diagrama fica vazio em vez de derrubar a tela."""
    if not raw:
        return []
    try:
        return validate(json.loads(raw))
    except (ValueError, DiagramError):
        return []


def dump(devices: list[dict]) -> str:
    return json.dumps(validate(devices), ensure_ascii=False, separators=(",", ":"))
