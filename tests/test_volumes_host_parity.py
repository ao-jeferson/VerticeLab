"""Paridade dos volumes do host: o Python e o Rust leem tests/fixtures/volumes_host_casos.json.

Gerado por tests/gerar_volumes_host.py. Aqui o Python é checado contra o fixture (montar é a função pura).
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
from gerar_volumes_host import CASOS, resumo  # noqa: E402
sys.path.insert(0, str(RAIZ / "app"))
import host_disks  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "volumes_host_casos.json").read_text(encoding="utf-8"))


class ParidadeDosVolumes(unittest.TestCase):
    def test_fixture_bate_com_o_python(self):
        self.assertEqual(len(FIXTURE), len(CASOS))
        for caso in FIXTURE:
            with self.subTest(caso=caso["nome"]):
                saida = host_disks.montar(caso["usage"], caso["volumes"], caso["unions"], caso["discos"],
                                          caso["erro"], caso["carregando"])
                self.assertEqual(resumo(saida), caso["esperado"])


if __name__ == "__main__":
    unittest.main()
