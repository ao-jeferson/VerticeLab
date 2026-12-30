"""Os envios das 600 rodadas pelo caminho do Python são os que tests/fixtures/comparacao_laco_casos.json guarda.

O Rust (backend-rs/src/alertas_estado.rs, comparacao_tests) roda as mesmas entradas e tem de bater rodada a rodada.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
import gerar_comparacao_laco  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "comparacao_laco_casos.json").read_text(encoding="utf-8"))


class ComparacaoDoLaco(unittest.TestCase):
    def test_envios_batem_com_o_fixture(self):
        self.assertEqual(gerar_comparacao_laco.rodar(), FIXTURE)


if __name__ == "__main__":
    unittest.main()
