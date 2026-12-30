"""Paridade do feed: o Python e o Rust leem o mesmo tests/fixtures/feed_casos.json.

Se a leitura mudar de um lado só, um dos dois testes quebra.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import feeds  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "feed_casos.json").read_text(encoding="utf-8"))


class ParidadeDoFeed(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                corpo = caso["texto"].encode("utf-8")
                if "esperado_erro" in caso:
                    with self.assertRaises(feeds.FeedError) as ctx:
                        feeds._view(corpo, caso["tipo"])
                    self.assertEqual(str(ctx.exception), caso["esperado_erro"])
                else:
                    self.assertEqual(feeds._view(corpo, caso["tipo"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
