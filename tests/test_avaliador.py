"""Um só avaliador de alertas: para cada valor do fixture, exatamente um dos dois lados avalia.

O Rust lê o mesmo tests/fixtures/avaliador_casos.json (backend-rs/src/avaliador.rs).
Enquanto RUST_PRONTO for False, "rust" ainda deixa o Python avaliando (com aviso).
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

    def test_rust_sem_envio_mantem_python_com_aviso(self):
        if avaliador.RUST_PRONTO:
            self.skipTest("Rust já envia avisos")
        self.assertTrue(avaliador.python_avalia("rust"))
        self.assertIn("continua avaliando", avaliador.aviso("rust"))
        self.assertIsNone(avaliador.aviso("python"))


if __name__ == "__main__":
    unittest.main()
