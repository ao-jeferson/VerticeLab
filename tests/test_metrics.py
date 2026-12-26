"""Métricas ao longo do tempo: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import history  # noqa: E402
import metrics  # noqa: E402

NOW = 1_800_000_000


class RecorderTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "h.db"
        self.store = history.History(self.path)
        self.addCleanup(self.store._db.close)
        self.rec = metrics.Recorder(self.store)

    def test_media_pelo_tempo_minimo_e_pico(self):
        self.rec.add(metrics.HOST, {"cpu": 10, "temp": None}, 30, NOW)
        self.rec.add(metrics.HOST, {"cpu": 100}, 10, NOW + 10)
        series = self.rec.series(metrics.HOST, "24h", NOW + 20)["series"]
        self.assertEqual(series["cpu"]["points"], [[NOW, 32.5, 10, 100]])
        self.assertEqual(set(series), {"cpu"})

    def test_bloco_gravado_no_meio_continua_somando(self):
        self.rec.add(metrics.HOST, {"rx": 100}, 60, NOW)
        self.rec.flush()
        self.rec.add(metrics.HOST, {"rx": 300}, 60, NOW + 60)
        rx = self.rec.series(metrics.HOST, "24h", NOW + 61)["series"]["rx"]
        self.assertEqual((len(rx["points"]), rx["avg"], rx["total"]), (1, 200, 24000))

    def test_semana_agrupa_por_hora(self):
        for i in range(24):
            self.rec.add(metrics.HOST, {"cpu": i}, 300, NOW + i * 300)
        points = self.rec.series(metrics.HOST, "7d", NOW + 7200)["series"]["cpu"]["points"]
        self.assertEqual([p[0] % 3600 for p in points], [0] * len(points))
        self.assertEqual(points[-1][3], 23)

    def test_apps_nao_se_misturam_com_o_servidor(self):
        self.rec.add(metrics.HOST, {"cpu": 50}, 60, NOW)
        self.rec.add("wiki", {"cpu": 5, "rx": 10}, 60, NOW)
        self.assertEqual(set(self.rec.apps("24h", NOW + 1)), {"wiki"})
        self.assertEqual(self.rec.apps("24h", NOW + 1)["wiki"]["rx"]["total"], 600)

    def test_gravacao_que_falha_nao_perde_as_leituras(self):
        self.rec.add(metrics.HOST, {"cpu": 5}, 60, NOW)
        real, self.rec._store = self.rec._store, None
        with self.assertRaises(AttributeError):
            self.rec.flush()
        self.rec._store = real
        self.assertEqual(self.rec.series(metrics.HOST, "24h", NOW + 1)["series"]["cpu"]["avg"], 5)

    def test_uma_semana_com_muitos_apps_cabe_em_poucos_megas(self):
        rows = [(f"app{a}", m, NOW + b * 900, 900.0, 0.0, 1.5 * b, 9.0)
                for a in range(50) for m in ("cpu", "memory", "rx", "tx") for b in range(8 * 96)]
        self.store.add_samples(rows)
        self.store._run("PRAGMA wal_checkpoint(TRUNCATE)")
        self.assertLess(self.path.stat().st_size, 12e6)
        self.store.prune(NOW + 30 * history.DAY)
        self.assertEqual(self.store._run("SELECT count(*) AS n FROM samples")[0]["n"], 0)

    def test_trafego_so_das_interfaces_fisicas(self):
        self.assertEqual(metrics.physical(["eth0", "tailscale0", "eth0.10"]), {"eth0"})
        self.assertEqual(metrics.physical(["wg0"]), {"wg0"})


if __name__ == "__main__":
    unittest.main()
