"""Alertas: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import alerts  # noqa: E402
import history  # noqa: E402

MIN = 60
WIKI = {"key": "app:wiki", "kind": "app", "app": "wiki", "text": "wiki: parado"}


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.store = history.History(Path(self.dir.name) / "h.db")
        self.addCleanup(self.store._db.close)
        self.settings = alerts.Settings(Path(self.dir.name) / "alerts.json").read()
        self.tracker = alerts.Tracker(self.store, 0)

    def step(self, minute, *conditions, unread=()):
        now = minute * MIN
        sent = self.tracker.step(list(conditions), self.settings, now, unread)
        self.tracker.mark_sent(sent, now)
        return [c["text"] for c in sent]

    def test_so_avisa_depois_da_espera_e_uma_vez(self):
        self.assertEqual([self.step(m, WIKI) for m in range(6)], [[], [], [], ["wiki: parado"], [], []])

    def test_reinicio_rapido_nao_avisa(self):
        self.step(0, WIKI)
        for m in range(1, 10):
            self.assertEqual(self.step(m), [])
        self.assertEqual(self.store.alerts(), [])

    def test_app_que_cai_e_volta_por_um_dia_avisa_pouco(self):
        sent = [t for m in range(24 * 60) for t in self.step(m, *([WIKI] if m % 10 < 5 else []))]
        self.assertEqual(len(sent), 4)  # a cada 6 horas, no máximo
        self.step(24 * 60 + 10)
        self.assertIsNotNone(self.store.alerts()[0]["ended"])

    def test_reiniciar_o_painel_nao_repete_o_aviso(self):
        for m in range(5):
            self.step(m, WIKI)
        self.tracker = alerts.Tracker(self.store, 60 * MIN)
        self.assertEqual(self.step(60, WIKI), [])
        self.assertEqual(len(self.store.alerts()), 1)

    def test_excluido_nao_volta_enquanto_o_problema_for_o_mesmo(self):
        for m in range(5):
            self.step(m, WIKI)
        self.tracker.delete(["app:wiki"], [])
        self.assertTrue(self.tracker.hidden("app:wiki"))
        self.assertEqual(self.store.alerts(), [])
        self.tracker = alerts.Tracker(self.store, 5 * MIN)  # vale também depois de reiniciar
        self.assertEqual(self.step(5, WIKI), [])
        self.assertTrue(self.tracker.hidden("app:wiki"))
        for m in range(6, 10):
            self.step(m)
        for m in range(400, 405):
            self.step(m, WIKI)
        self.assertFalse(self.tracker.hidden("app:wiki"))
        self.assertEqual(len(self.store.alerts()), 1)

    def test_excluido_antes_da_espera_nao_avisa(self):
        self.step(0, WIKI)
        self.tracker.delete(["app:wiki"], [])
        self.assertEqual([t for m in range(1, 8) for t in self.step(m, WIKI)], [])
        self.assertEqual(self.store.alerts(), [])

    def test_exclui_do_historico_um_ou_todos(self):
        ids = [self.store.open_alert({**WIKI, "key": f"app:{n}"}, n) for n in range(4)]
        self.tracker.delete([], ids[:1])
        self.assertEqual([a["id"] for a in self.store.alerts(0)], ids[:0:-1])
        self.assertEqual(len(self.store.alerts(2)), 2)
        self.tracker.delete([], [], everything=True)
        self.assertEqual(self.store.alerts(0), [])

    def test_banco_antigo_ganha_a_coluna(self):
        path = Path(self.dir.name) / "antigo.db"
        old = history.sqlite3.connect(path)
        old.execute("CREATE TABLE alerts (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, kind TEXT NOT NULL, app TEXT NOT NULL, "
                    "text TEXT NOT NULL, started INTEGER NOT NULL, ended INTEGER, notified INTEGER)")
        old.execute("INSERT INTO alerts (key, kind, app, text, started) VALUES ('app:a', 'app', 'a', 'a', 1)")
        old.commit()
        old.close()
        store = history.History(path)
        self.addCleanup(store._db.close)
        self.assertEqual(len(store.alerts()), 1)

    def test_envio_que_falhou_e_tentado_de_novo(self):
        self.settings["wait_minutes"] = 0
        self.assertEqual(len(self.tracker.step([WIKI], self.settings, 0)), 1)
        self.assertEqual(self.step(1, WIKI), ["wiki: parado"])
        self.assertEqual(self.step(2, WIKI), [])

    def test_silencio_segura_e_solta_no_fim(self):
        self.settings["quiet"] = {"enabled": True, "start": "00:00", "end": "01:00", "timezone": "UTC"}
        self.assertEqual([t for m in range(60) for t in self.step(m, WIKI)], [])
        self.assertEqual(self.step(60, WIKI), ["wiki: parado"])

    def test_leitura_que_falha_nao_encerra_o_alerta(self):
        for m in range(4):
            self.step(m, WIKI)
        for m in range(4, 30):
            self.step(m, unread=("app",))
        self.assertIsNone(self.store.alerts()[0]["ended"])

    def test_limpeza_mantem_alerta_aberto(self):
        for m in range(4):
            self.step(m, WIKI)
        self.store.prune()
        self.assertEqual(len(self.store.open_alerts()), 1)


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.settings = alerts.Settings(Path(self.dir.name) / "alerts.json")

    def test_muda_so_o_que_veio(self):
        self.settings.update({"limits": {"disk": 70}})
        self.assertEqual(self.settings.read()["limits"], {"disk": 70, "memory": 90, "temp": 80})

    def test_recusa_valor_ruim_sem_gravar(self):
        for bad in ({"limits": {"disk": 10}}, {"wait_minutes": 90}, {"quiet": {"start": "25:00"}},
                    {"quiet": {"timezone": "Lua/Cratera"}}, {"quiet": {"timezone": "../etc"}},
                    {"quiet": {"enabled": True, "start": "10:00", "end": "10:00"}}):
            with self.assertRaises(ValueError, msg=bad):
                self.settings.update(bad)
        self.assertEqual(self.settings.read(), alerts.DEFAULTS)

    def test_silencio_por_app(self):
        muted = self.settings.mute("wiki", 100)["muted"]
        self.assertTrue(alerts.is_muted(muted, "wiki", 50))
        self.assertFalse(alerts.is_muted(muted, "wiki", 150))
        self.assertTrue(alerts.is_muted({"wiki": 0}, "wiki", 9e9))
        self.assertEqual(self.settings.mute("wiki", None)["muted"], {})
        self.assertEqual(alerts.DEFAULTS["muted"], {})

    def test_silencio_atravessa_a_meia_noite_no_fuso_escolhido(self):
        quiet = {"enabled": True, "start": "22:00", "end": "07:00", "timezone": "America/Sao_Paulo"}
        at = lambda h: datetime(2026, 1, 10, h, tzinfo=timezone.utc).timestamp()  # noqa: E731
        self.assertTrue(alerts.is_quiet(quiet, at(2)))    # 23h em São Paulo
        self.assertTrue(alerts.is_quiet(quiet, at(9)))    # 6h
        self.assertFalse(alerts.is_quiet(quiet, at(10)))  # 7h


class ConditionsTest(unittest.TestCase):
    def test_um_alerta_por_app(self):
        c = lambda name, status, project="arr", **k: {"name": name, "status": status, "project": project, **k}  # noqa: E731
        found = alerts.app_conditions([
            c("sonarr", "exited"), c("radarr", "restarting"), c("migra", "exited", finished=True),
            c("blog", "running", "avulso", health="unhealthy"), c("ok", "running", "avulso"),
        ])
        self.assertEqual([f["text"] for f in found],
                         ["arr: sonarr parado, radarr reiniciando sem parar", "blog: sem responder à verificação de saúde"])

    def test_todos_os_volumes_contam(self):
        metrics = {"mem_total_gb": 10, "mem_used_gb": 1, "temp_c": 89.5}
        volumes = [{"device": "sda", "mount": "/", "percent": 40}, {"device": "sda", "mount": "/srv", "percent": 97}]
        found = alerts.host_conditions(metrics, volumes, alerts.DEFAULTS["limits"])
        self.assertEqual([f["text"] for f in found], ["Disco sda em 97% de uso (/srv)", "Processador a 89,5 °C"])

    def test_smart(self):
        ok, bad = {"healthy": True, "pending": 0}, {"healthy": False, "pending": 8}
        self.assertEqual(alerts.smart_changes(None, ok), ([], False))
        self.assertEqual(alerts.smart_changes(ok, bad),
                         (["o SMART passou a prever falha", "setores pendentes subiram de 0 para 8"], True))
        self.assertEqual(alerts.smart_changes(bad, ok), (["o SMART voltou a indicar disco saudável"], False))
        # Voltou ao normal, mas falhou há pouco: continua sendo alerta por 24 horas.
        disk = {"name": "sda", "serial": "S1", "healthy": True}
        log = [{"ts": 200, "disk": "S1", "text": "voltou", "worse": 0}, {"ts": 100, "disk": "S1", "text": "o SMART passou a prever falha", "worse": 1}]
        self.assertEqual(len(alerts.smart_conditions([disk], log, 300)), 1)
        self.assertEqual(alerts.smart_conditions([disk], log, 100 + 25 * 3600), [])


if __name__ == "__main__":
    unittest.main()
