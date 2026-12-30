"""Paridade do bloqueio de endereço: o Python e o Rust leem o mesmo tests/fixtures/endereco_casos.json.

Só endereços literais (sem consulta de DNS), para o teste rodar sem internet.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import safe_fetch  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "endereco_casos.json").read_text(encoding="utf-8"))


class ParidadeDoEndereco(unittest.TestCase):
    def test_casos_batem_com_o_fixture(self):
        for caso in CASOS:
            with self.subTest(caso=caso["nome"]):
                if "erro" in caso:
                    with self.assertRaises(safe_fetch.UnsafeAddress) as ctx:
                        safe_fetch.check_url(caso["url"])
                    self.assertEqual(str(ctx.exception), caso["erro"])
                else:
                    self.assertEqual(safe_fetch.check_url(caso["url"]), caso["url"])


if __name__ == "__main__":
    unittest.main()
