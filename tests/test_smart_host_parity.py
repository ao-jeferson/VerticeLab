"""Paridade do resumo SMART: o Python e o Rust leem tests/fixtures/smart_host_casos.json."""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "smart_host_casos.json").read_text(encoding="utf-8"))


class ParidadeDoSmart(unittest.TestCase):
    def test_resumo_bate_com_o_fixture(self):
        for caso in FIXTURE:
            with self.subTest(caso=caso["nome"]):
                self.assertEqual(host_disks.parse_smart(caso["codigo"], caso["dados"]), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
