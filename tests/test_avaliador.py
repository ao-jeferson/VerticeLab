"""Um só avaliador de alertas: para cada valor do fixture, exatamente um dos dois lados avalia.

O Rust lê o mesmo tests/fixtures/avaliador_casos.json (backend-rs/src/avaliador.rs).
Com RUST_PRONTO True, "rust" deixa só o Rust avaliando.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import avaliador  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "avaliador_casos.json").read_text(encoding="utf-8"))


class UmSoAvaliador(unittest.TestCase):
    def test_python_e_rust_nunca_ficam_ativos_juntos(self):
        for caso in CASOS:
            with self.subTest(valor=caso["valor"]):
                self.assertEqual(caso["python"] + caso["rust"], 1)
                self.assertEqual(avaliador.python_avalia(caso["valor"]), caso["python"])

    def test_padrao_e_python(self):
        self.assertTrue(avaliador.python_avalia(""))
        self.assertEqual(avaliador.escolhido(""), "python")

    def test_rust_escolhido_tira_o_python(self):
        self.assertTrue(avaliador.RUST_PRONTO)
        self.assertFalse(avaliador.python_avalia("rust"))
        self.assertIsNone(avaliador.aviso("rust"))
        self.assertTrue(avaliador.python_avalia("python"))


if __name__ == "__main__":
    unittest.main()
