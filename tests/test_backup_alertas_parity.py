"""Paridade dos alertas de backup: o Python ainda produz o que tests/fixtures/backup_alertas_casos.json guarda.

O Rust (backend-rs/src/alertas_backup.rs) lê o mesmo fixture.
"""
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
import gerar_backup_alertas  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "backup_alertas_casos.json").read_text(encoding="utf-8"))


class ParidadeDosAlertasDeBackup(unittest.TestCase):
    def test_alertas_e_pausados_batem_com_o_fixture(self):
        for caso in FIXTURE:
            with self.subTest(caso=caso["nome"]):
                atual = gerar_backup_alertas._rodar(caso["estado"], caso["job"], caso["texto"])
                self.assertEqual(atual, caso["esperado"])


if __name__ == "__main__":
    unittest.main()
