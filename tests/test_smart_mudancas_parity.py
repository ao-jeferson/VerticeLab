"""As mudanças do SMART que a rota /api/disks/smart mostra batem com o fixture que o Rust também lê."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
sys.path.insert(0, str(RAIZ / "tests"))
import alerts  # noqa: E402
import gerar_smart_mudancas  # noqa: E402
import history  # noqa: E402


class SmartMudancasParidade(unittest.TestCase):
    def test_fixture_bate_com_o_python(self):
        casos = json.loads((RAIZ / "tests" / "fixtures" / "smart_mudancas_casos.json").read_text(encoding="utf-8"))
        self.assertEqual(gerar_smart_mudancas.gera(), casos)

    def test_corta_em_dez(self):
        casos = gerar_smart_mudancas.gera()
        grande = next(c for c in casos if c["nome"].startswith("mais de dez"))
        self.assertEqual(len(grande["esperado"][0]["changes"]), 10)


if __name__ == "__main__":
    unittest.main()
