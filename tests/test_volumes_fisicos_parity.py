"""Descoberta de discos e volumes sobre a árvore falsa: o Python ainda produz o que o fixture guarda.

O Rust (backend-rs/src/discos_host.rs) monta a mesma árvore e confere a mesma saída.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
import gerar_volumes_fisicos  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "volumes_fisicos_casos.json").read_text(encoding="utf-8"))


class DescobertaDeVolumes(unittest.TestCase):
    def test_saida_bate_com_o_fixture(self):
        atual = gerar_volumes_fisicos.rodar()
        self.assertEqual(atual["discos"], FIXTURE["discos"])
        self.assertEqual(atual["volumes"], FIXTURE["volumes"])


if __name__ == "__main__":
    unittest.main()
