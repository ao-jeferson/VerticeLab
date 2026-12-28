"""Rodar em app/: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app_update  # noqa: E402

PLAN = app_update.plan_batch


def row(app, unsafe=None, failed=False, error=""):
    return {"app": app, "changes": [{"service": app, "from": "1", "to": "2"}], "unsafe": unsafe or [],
            "failed_before": failed, "error": error}


ROWS = {r["app"]: r for r in [
    row("affine"),
    row("bookstack", unsafe=[{"service": "bookstack", "files": ["/app/public/uploads/x.png"]}]),
    row("gitea", failed=True),
    row("kopia", error="registro fora do ar"),
]}


class PlanBatchTest(unittest.TestCase):
    def test_leva_so_o_que_foi_confirmado_em_ordem(self):
        self.assertEqual(PLAN(ROWS, ["affine"], []), ["affine"])
        self.assertEqual(PLAN(ROWS, ["affine", "bookstack"], ["bookstack"]), ["affine", "bookstack"])

    def test_sem_nada_escolhido_recusa(self):
        with self.assertRaises(ValueError):
            PLAN(ROWS, [], [])

    def test_app_fora_da_previa_recusa(self):
        with self.assertRaisesRegex(ValueError, "não tem versão nova"):
            PLAN(ROWS, ["plex"], [])

    def test_dados_em_risco_sem_aceite_recusa(self):
        with self.assertRaisesRegex(ValueError, "dados dentro do container"):
            PLAN(ROWS, ["bookstack"], [])

    def test_aceite_sem_confirmacao_recusa(self):
        with self.assertRaisesRegex(ValueError, "não foi confirmado"):
            PLAN(ROWS, ["affine"], ["bookstack"])

    def test_falha_anterior_fica_de_fora(self):
        with self.assertRaisesRegex(ValueError, "já falhou"):
            PLAN(ROWS, ["gitea"], [])

    def test_erro_de_verificacao_recusa(self):
        with self.assertRaisesRegex(ValueError, "não pode ser verificado"):
            PLAN(ROWS, ["kopia"], [])

    def test_confirmacao_repetida_nao_duplica(self):
        self.assertEqual(PLAN(ROWS, ["affine", "affine"], []), ["affine"])


if __name__ == "__main__":
    unittest.main()
