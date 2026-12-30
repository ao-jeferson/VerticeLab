"""Paridade do Minecraft: o Python e o Rust leem o mesmo tests/fixtures/minecraft_casos.json.

Só cobre o que não depende de rede: varint, resposta de status e pacote. A conexão fica de fora.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import minecraft  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "minecraft_casos.json").read_text(encoding="utf-8"))


class ParidadeDoMinecraft(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                if caso["tipo"] == "varint":
                    self.assertEqual(minecraft.encode_varint(caso["valor"]).hex(), caso["hex"])
                    continue
                if caso["tipo"] == "status":
                    entrada = lambda: minecraft.parse_status(caso["texto"])  # noqa: E731
                else:
                    entrada = lambda: minecraft._status_body(bytes.fromhex(caso["hex"]))  # noqa: E731
                if "esperado_erro" in caso:
                    with self.assertRaises(minecraft.MinecraftError):
                        entrada()
                else:
                    self.assertEqual(entrada(), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
