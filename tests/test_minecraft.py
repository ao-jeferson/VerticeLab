"""Servidor Minecraft no Início: python3 -m unittest discover tests"""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import home_widgets  # noqa: E402
import minecraft  # noqa: E402


def status_packet(doc: dict) -> bytes:
    raw = json.dumps(doc).encode("utf-8")
    body = b"\x00" + minecraft.encode_varint(len(raw)) + raw
    return minecraft.encode_varint(len(body)) + body


DOC = {
    "version": {"name": "1.21.4", "protocol": 769},
    "players": {"max": 20, "online": 3},
    "description": {"text": "Oi ", "extra": [{"text": "mundo"}]},
}


class Wire(unittest.TestCase):
    def test_varint_round_trip(self):
        self.assertEqual(minecraft.encode_varint(300), b"\xac\x02")
        self.assertEqual(minecraft.encode_varint(-1), b"\xff\xff\xff\xff\x0f")

    def test_status_body(self):
        body = status_packet(DOC)[len(minecraft.encode_varint(len(status_packet(DOC)) - 1)):]
        view = minecraft._status_body(body)
        self.assertEqual(view, {"online": True, "version": "1.21.4", "players": 3, "max": 20, "motd": "Oi mundo"})

    def test_rejects_other_packet(self):
        with self.assertRaises(minecraft.MinecraftError):
            minecraft._status_body(b"\x05\x01\x02")

    def test_fake_server_round_trip(self):
        async def serve(reader, writer):
            n = await minecraft.read_varint(reader)
            await reader.readexactly(n)
            m = await minecraft.read_varint(reader)
            await reader.readexactly(m)
            writer.write(status_packet(DOC))
            await writer.drain()
            writer.close()

        async def run():
            srv = await asyncio.start_server(serve, "127.0.0.1", 0)
            port = srv.sockets[0].getsockname()[1]
            async with srv:
                return await minecraft._query("127.0.0.1", port)

        with mock.patch.object(minecraft, "_cache", {}):
            self.assertEqual(asyncio.run(run())["players"], 3)

    def test_offline_server(self):
        with mock.patch.object(minecraft, "_cache", {}), mock.patch.object(minecraft, "_query", mock.AsyncMock(side_effect=minecraft.MinecraftError("x"))):
            view = asyncio.run(minecraft.status("127.0.0.1:1"))
        self.assertFalse(view["online"])


class Address(unittest.TestCase):
    def test_valid_and_invalid(self):
        self.assertEqual(home_widgets._address(" mundo.exemplo.com:25565 "), "mundo.exemplo.com:25565")
        self.assertEqual(home_widgets._address("192.168.1.10"), "192.168.1.10")
        for bad in ("http://x.com", "x.com:0", "x.com:70000", "x y", "x/../y", ""):
            with self.assertRaises(ValueError):
                home_widgets._address(bad)


if __name__ == "__main__":
    unittest.main()
