"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import version_notes  # noqa: E402

BEFORE = """
services:
  web:
    image: nginx:1.27
    environment:
      MODO: simples
      SENHA: antiga
"""

AFTER = """
services:
  web:
    image: nginx:1.27
    environment:
      MODO: avancado
      SENHA: nova
"""


class ChangesTest(unittest.TestCase):
    def test_nomeia_variavel_que_muda_de_valor_sem_mostrar_o_valor(self):
        found = version_notes.changes(BEFORE, AFTER)
        self.assertIn("Muda o valor da variável MODO", found)
        self.assertIn("Muda o valor da variável SENHA", found)
        self.assertFalse(any("simples" in item or "antiga" in item or "avancado" in item for item in found))

    def test_lista_KEY_VALOR_tambem_compara_valores(self):
        before = "services:\n  web:\n    image: x\n    environment:\n      - PORTA=80\n"
        after = "services:\n  web:\n    image: x\n    environment:\n      - PORTA=8080\n"
        self.assertEqual(version_notes.changes(before, after), ["Muda o valor da variável PORTA"])

    def test_sem_mudanca_nao_lista_nada(self):
        self.assertEqual(version_notes.changes(BEFORE, BEFORE), [])

    def test_variavel_nova_continua_sendo_so_entrada(self):
        after = AFTER.replace("MODO: avancado", "MODO: avancado\n      NOVA: 1")
        found = version_notes.changes(BEFORE, after)
        self.assertIn("Entra a variável NOVA", found)
        self.assertFalse(any("Muda o valor da variável NOVA" in item for item in found))


if __name__ == "__main__":
    unittest.main()
