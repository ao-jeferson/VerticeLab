"""Paridade de excluir alertas: o Python repete tests/fixtures/alertas_excluir_casos.json, que o Rust também lê."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
from gerar_alertas_excluir import rodar  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "alertas_excluir_casos.json").read_text(encoding="utf-8"))


class ParidadeDeExcluir(unittest.TestCase):
    def test_rodadas_batem_com_o_fixture(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(rodar(Path(pasta) / "history.db"), FIXTURE["rodadas"])

    def test_fixture_cobre_os_tres_jeitos_de_excluir(self):
        exclusoes = [r["exclusao"] for r in FIXTURE["rodadas"] if r["exclusao"]]
        self.assertTrue(any(e["keys"] for e in exclusoes))
        self.assertTrue(any(e["ids"] for e in exclusoes))
        self.assertTrue(any(e["all"] for e in exclusoes))


if __name__ == "__main__":
    unittest.main()
