"""Os leitores de ajustes e canais do Python batem com o fixture que o Rust também lê."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
import gerar_config_alertas  # noqa: E402


class ConfigAlertasParidade(unittest.TestCase):
    def test_fixture_bate_com_o_python(self):
        casos = json.loads((RAIZ / "tests" / "fixtures" / "config_alertas_casos.json").read_text(encoding="utf-8"))
        self.assertEqual(gerar_config_alertas.gera(), casos)


if __name__ == "__main__":
    unittest.main()
