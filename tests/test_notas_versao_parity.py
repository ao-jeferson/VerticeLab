"""Paridade das notas de versão: o Python e o Rust leem o mesmo tests/fixtures/notas_versao_casos.json.

Cobre a divisão do CHANGELOG, as releases e a montagem. A leitura da rede fica de fora.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import release_notes  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "notas_versao_casos.json").read_text(encoding="utf-8"))


class ParidadeDasNotas(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                if caso["tipo"] == "secoes":
                    self.assertEqual(release_notes.sections(caso["entrada"]), caso["esperado"])
                elif caso["tipo"] == "releases":
                    self.assertEqual(release_notes.releases(caso["entrada"]), caso["esperado"])
                else:
                    e = caso["entrada"]
                    self.assertEqual(release_notes.montar(e["secoes"], e["publicadas"], e["erros"], e["versao"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
