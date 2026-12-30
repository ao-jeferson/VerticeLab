"""Paridade da visão de containers para o alerta: o Python e o Rust leem tests/fixtures/containers_alertas_casos.json.

Gerado por tests/gerar_containers_alertas.py. O Python é checado contra o fixture.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
from gerar_containers_alertas import CASOS, visao  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "containers_alertas_casos.json").read_text(encoding="utf-8"))


class ParidadeDosContainers(unittest.TestCase):
    def test_visao_e_condicoes_batem_com_o_fixture(self):
        for caso, esperado in zip(CASOS, FIXTURE):
            with self.subTest(caso=caso["nome"]):
                visoes = [v for v in (visao(c) for c in caso["containers"]) if v is not None]
                self.assertEqual(visoes, esperado["visao"])
                self.assertEqual(alerts.app_conditions(visoes), esperado["condicoes"])


if __name__ == "__main__":
    unittest.main()
