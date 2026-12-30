"""Paridade do calendário .ics: o Python e o Rust leem o mesmo tests/fixtures/calendario_ics_casos.json.

Se o leitor mudar de um lado só, um dos dois testes quebra.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import calendar_ics  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "calendario_ics_casos.json").read_text(encoding="utf-8"))


class ParidadeDoCalendario(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                if "esperado_erro" in caso:
                    with self.assertRaises(calendar_ics.CalendarError) as ctx:
                        calendar_ics.parse(caso["texto"])
                    self.assertEqual(str(ctx.exception), caso["esperado_erro"])
                else:
                    self.assertEqual(calendar_ics.parse(caso["texto"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
