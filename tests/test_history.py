"""Histórico do painel: python3 -m unittest discover tests"""
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import history  # noqa: E402
import metrics  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "history.db"
        self.db = history.History(self.path)

    def tearDown(self):
        self.db._db.close()
        self.dir.cleanup()


class Activity(Base):
    def test_continua_depois_de_reabrir(self):
        self.db.add_activity("app", "wiki reiniciado", now=0.5 + 1_700_000_000)
        self.db._db.close()
        self.db = history.History(self.path)
        self.assertEqual(self.db.activity()[0]["detail"], "wiki reiniciado")
        self.assertEqual(self.db.activity()[0]["time"], "2023-11-14T22:13:20Z")

    def test_paginas_nao_repetem(self):
        for i in range(5):
            self.db.add_activity("app", str(i))
        first = self.db.activity(limit=2)
        second = self.db.activity(limit=2, before=first[-1]["id"])
        self.assertEqual([a["detail"] for a in first + second], ["4", "3", "2", "1"])

    def test_busca_filtra_e_trata_curinga_como_texto(self):
        self.db.add_activity("app", "wiki 100% pronto")
        self.db.add_activity("app", "blog pronto")
        self.assertEqual(len(self.db.activity(search="WIKI")), 1)
        self.assertEqual(len(self.db.activity(search="%")), 1)
        self.assertEqual(self.db.activity(hide=("app",)), [])

    def test_limpeza_por_idade_e_quantidade(self):
        self.db.add_activity("app", "antigo", now=time.time() - 91 * history.DAY)
        with self.db._db:
            for i in range(history.ACTIVITY_MAX + 10):
                self.db.add_activity("app", str(i))
        self.db.prune()
        items = self.db.activity(limit=99999)
        self.assertEqual(len(items), history.ACTIVITY_MAX)
        self.assertNotIn("antigo", [a["detail"] for a in items])

    def test_arquivo_corrompido_nao_impede_o_painel_de_abrir(self):
        self.db._db.close()
        self.path.write_bytes(b"lixo" * 5000)
        self.db = history.History(self.path)
        self.assertEqual(self.db.activity(), [])
        self.assertTrue(self.path.with_suffix(".corrompido").exists())


class MetricsRange(unittest.TestCase):
    def test_30d_range_and_retention(self):
        self.assertEqual(metrics.RANGES["30d"], (30 * 86400, 6 * 3600, 6 * 3600))
        self.assertGreaterEqual(history.SAMPLE_DAYS, 31)


if __name__ == "__main__":
    unittest.main()
