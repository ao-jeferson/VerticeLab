"""Paridade das regras de alerta: o Python e o Rust leem tests/fixtures/alertas_regras_casos.json.

Gerado por tests/gerar_alertas_regras.py. Se a regra mudar de um lado só, um dos dois testes quebra.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "alertas_regras_casos.json").read_text(encoding="utf-8"))


class ParidadeDasRegras(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                e = caso["entrada"]
                f = caso["funcao"]
                if f == "host":
                    got = alerts.host_conditions(e["metrics"], e["volumes"], e["limits"])
                elif f == "apps":
                    got = alerts.app_conditions(e["containers"])
                elif f == "servicos":
                    got = alerts.service_conditions(e["routes"], set(e["broken"]))
                elif f == "smart_conditions":
                    got = alerts.smart_conditions(e["disks"], e["log"], e["now"])
                elif f == "smart_reading":
                    got = alerts.smart_reading(e["disk"])
                elif f == "smart_changes":
                    mudancas, piorou = alerts.smart_changes(e["before"], e["after"])
                    got = {"mudancas": mudancas, "piorou": piorou}
                elif f == "is_quiet":
                    got = alerts.is_quiet(e["quiet"], e["now"])
                elif f == "is_muted":
                    got = alerts.is_muted(e["muted"], e["app"], e["now"])
                else:
                    self.fail(f)
                self.assertEqual(got, caso["esperado"])


if __name__ == "__main__":
    unittest.main()
