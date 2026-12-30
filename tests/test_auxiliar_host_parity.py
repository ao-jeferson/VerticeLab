"""Paridade do container auxiliar: o Python ainda monta o que tests/fixtures/auxiliar_host_casos.json guarda.

O Rust (backend-rs/src/auxiliar_host.rs) lê o mesmo fixture e monta a mesma configuração.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
sys.path.insert(0, str(RAIZ / "app"))
import gerar_auxiliar_host  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "auxiliar_host_casos.json").read_text(encoding="utf-8"))


class ParidadeDoAuxiliar(unittest.TestCase):
    def test_configuracao_bate_com_o_fixture(self):
        for caso in gerar_auxiliar_host.CASOS:
            with self.subTest(caso=caso["nome"]):
                atual = caso["criacao"]()
                esperado = next(c for c in FIXTURE if c["nome"] == caso["nome"])["criacao"]
                atual.pop("image", None)
                esperado.pop("image", None)
                self.assertEqual(atual, esperado)


if __name__ == "__main__":
    unittest.main()
