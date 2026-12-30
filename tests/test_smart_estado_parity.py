"""Paridade do estado do SMART: o Python ainda produz o que tests/fixtures/smart_estado_casos.json guarda.

O Rust (backend-rs/src/alertas_estado.rs, smart_tests) roda a mesma sequência sobre o próprio store.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
import gerar_smart_estado  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "smart_estado_casos.json").read_text(encoding="utf-8"))


class ParidadeDoEstadoDoSmart(unittest.TestCase):
    def test_sequencia_bate_com_o_fixture(self):
        atual = gerar_smart_estado.rodar()
        self.assertEqual(atual, FIXTURE)


if __name__ == "__main__":
    unittest.main()
