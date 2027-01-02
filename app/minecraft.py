"""Estado de um servidor Minecraft (Java) pelo protocolo de consulta de lista, sem chave nem serviço de terceiros.

O servidor abre a conexão com o endereço salvo no widget e guarda a resposta por 60 segundos.
"""
from __future__ import annotations


from __future__ import annotations
import asyncio
import json
import time

DEFAULT_PORT = 25565
FRESH = 60
TIMEOUT = 5.0
MAX_BYTES = 64 * 1024
_cache: dict[tuple, dict] = {}


class MinecraftError(Exception):
    """Servidor fora do ar ou resposta que não é de Minecraft."""


def encode_varint(value: int) -> bytes:
    out = bytearray()
    value &= 0xFFFFFFFF
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


async def read_varint(reader: asyncio.StreamReader) -> int:
    result = shift = 0
    while True:
        byte = (await reader.readexactly(1))[0]
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result
        shift += 7
        if shift > 35:
            raise MinecraftError("Resposta com número inválido.")


def _string(text: str) -> bytes:
    raw = text.encode("utf-8")
    return encode_varint(len(raw)) + raw


def _packet(payload: bytes) -> bytes:
    return encode_varint(len(payload)) + payload


def _motd(desc) -> str:
    if isinstance(desc, str):
        return desc.strip()[:200]
    if isinstance(desc, dict):
        parts = [str(desc.get("text", ""))] + [_motd(x) for x in desc.get("extra", []) if isinstance(x, (dict, str))]
        return "".join(parts).strip()[:200]
    return ""


def parse_status(raw: str) -> dict:
    try:
        data = json.loads(raw)
        players = data.get("players") or {}
        return {
            "online": True,
            "version": str((data.get("version") or {}).get("name", ""))[:60],
            "players": int(players.get("online", 0)),
            "max": int(players.get("max", 0)),
            "motd": _motd(data.get("description", "")),
        }
    except (ValueError, TypeError, AttributeError) as exc:
        raise MinecraftError("O servidor respondeu algo que não é de Minecraft.") from exc


def _varint_at(buf: bytes, pos: int) -> tuple[int, int]:
    result = shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return result, pos
        shift += 7
        if shift > 35:
            raise MinecraftError("Resposta com número inválido.")


def _status_body(body: bytes) -> dict:
    """Corpo do pacote: id 0x00, depois o texto JSON com o tamanho na frente."""
    packet_id, pos = _varint_at(body, 0)
    if packet_id != 0:
        raise MinecraftError("O servidor respondeu algo que não é de Minecraft.")
    size, pos = _varint_at(body, pos)
    return parse_status(body[pos:pos + size].decode("utf-8"))


async def _query(host: str, port: int) -> dict:
    try:
        reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), TIMEOUT)
    except (OSError, asyncio.TimeoutError) as exc:
        raise MinecraftError("Servidor offline ou inacessível.") from exc
    try:
        # Protocolo -1 significa "qualquer versão"; 1 é o estado de status.
        handshake = _packet(b"\x00" + encode_varint(-1) + _string(host) + port.to_bytes(2, "big") + b"\x01")
        writer.write(handshake + _packet(b"\x00"))
        await writer.drain()
        length = await asyncio.wait_for(read_varint(reader), TIMEOUT)
        if length > MAX_BYTES:
            raise MinecraftError("Resposta grande demais.")
        body = await asyncio.wait_for(reader.readexactly(length), TIMEOUT)
        return _status_body(body)
    except (asyncio.IncompleteReadError, asyncio.TimeoutError, OSError, IndexError, UnicodeDecodeError) as exc:
        raise MinecraftError("O servidor não respondeu como Minecraft.") from exc
    finally:
        writer.close()


async def status(address: str) -> dict:
    host, _, port_text = address.rpartition(":")
    if not host:
        host, port_text = address, ""
    port = int(port_text) if port_text.isdigit() else DEFAULT_PORT
    key = (host, port)
    hit = _cache.get(key)
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    try:
        view = await _query(host, port)
    except MinecraftError:
        view = {"online": False, "version": "", "players": 0, "max": 0, "motd": ""}
    if len(_cache) >= 100:
        _cache.pop(next(iter(_cache)))
    _cache[key] = {**view, "at": time.time()}
    return _cache[key]
