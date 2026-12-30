"""Paridade do MQTT: o Python e o Rust leem tests/fixtures/mqtt_casos.json.

Gerado por tests/gerar_mqtt.py. Aqui o Python é checado contra o fixture com paho simulado.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
from gerar_mqtt import CASOS, rodar  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "mqtt_casos.json").read_text(encoding="utf-8"))


class ParidadeDoMqtt(unittest.TestCase):
    def test_fixture_bate_com_o_python(self):
        self.assertEqual(len(FIXTURE), len(CASOS))
        for caso in FIXTURE:
            with self.subTest(caso=caso["nome"]):
                self.assertEqual(rodar(caso), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
