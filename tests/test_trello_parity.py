"""Paridade do Trello: o Python e o Rust leem o mesmo tests/fixtures/trello_casos.json.

Cobre o ID da lista e a montagem dos cartões. A chamada ao Trello fica de fora.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import trello  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "trello_casos.json").read_text(encoding="utf-8"))


class ParidadeDoTrello(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                if caso["tipo"] == "id":
                    if "esperado_erro" in caso:
                        with self.assertRaises(ValueError) as ctx:
                            trello.check_list_id(caso["entrada"])
                        self.assertEqual(str(ctx.exception), caso["esperado_erro"])
                    else:
                        self.assertEqual(trello.check_list_id(caso["entrada"]), caso["esperado"])
                else:
                    self.assertEqual(trello.to_data(caso["entrada"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
