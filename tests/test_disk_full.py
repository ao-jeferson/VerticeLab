"""Com o disco cheio o painel precisa abrir e o aviso de disco cheio precisa sair."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import host_admin  # noqa: E402
import alerts  # noqa: E402
import history  # noqa: E402
import metrics  # noqa: E402

NOW = 1_800_000_000
DISK = {"key": "disk:sda1:/", "kind": "disk", "app": "", "text": "Disco sda1 em 100% de uso (/)"}


def fill(store: history.History) -> None:
    """Toda gravação passa a falhar com OperationalError, como no disco cheio, e a leitura continua."""
    store._run("PRAGMA query_only = 1")


def release(store: history.History) -> None:
    store._run("PRAGMA query_only = 0")


class DiskFull(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.db"
        self.store = history.History(self.path)
        self.addCleanup(self.store._db.close)
        self.settings = {**alerts.DEFAULTS, "wait_minutes": 3, "repeat_hours": 6}

    def test_alert_is_sent_once_and_recorded_later(self):
        tracker = alerts.Tracker(self.store, NOW)
        fill(self.store)
        self.assertEqual(tracker.step([DISK], self.settings, NOW), [])
        self.assertEqual(tracker.step([DISK], self.settings, NOW + 180), [DISK])
        tracker.mark_sent([DISK], NOW + 180)
        self.assertEqual(tracker.step([DISK], self.settings, NOW + 210), [])
        self.assertEqual(self.store.alerts(), [])
        release(self.store)
        self.assertEqual(tracker.step([DISK], self.settings, NOW + 240), [])
        saved, = self.store.alerts()
        self.assertTrue(saved["notified"])
        self.assertEqual(saved["started"], history.iso(NOW))

    def test_repeat_interval_holds_without_storage(self):
        tracker = alerts.Tracker(self.store, NOW)
        fill(self.store)
        tracker.step([DISK], self.settings, NOW)
        tracker.mark_sent(tracker.step([DISK], self.settings, NOW + 180), NOW + 180)
        tracker.step([], self.settings, NOW + 400)
        tracker.step([DISK], self.settings, NOW + 500)
        self.assertEqual(tracker.step([DISK], self.settings, NOW + 700), [])

    def test_metrics_wait_in_memory(self):
        recorder = metrics.Recorder(self.store)
        fill(self.store)
        recorder.add(metrics.HOST, {"cpu": 10}, 60, NOW)
        self.assertEqual(recorder.series(metrics.HOST, "24h", NOW)["series"], {})
        self.assertEqual(recorder.apps("24h", NOW), {})
        release(self.store)
        self.assertEqual(recorder.series(metrics.HOST, "24h", NOW)["series"]["cpu"]["avg"], 10)

    def test_opens_in_memory_when_file_cannot_be_used(self):
        blocked = self.path.parent / "pasta.db"
        blocked.mkdir()  # "unable to open database file", o mesmo tipo de erro do disco cheio
        store = history.History(blocked)
        self.addCleanup(store._db.close)
        store.add_activity("publicar", "wiki")
        self.assertEqual([a["action"] for a in store.activity()], ["publicar", "histórico"])

    def test_host_action_goes_on_without_audit_file(self):
        audit = self.path.parent / "audit.jsonl"
        with mock.patch.object(host_admin, "AUDIT_FILE", audit), mock.patch.object(host_admin, "on_record", None):
            host_admin.record("chefe", "limpar", "pedido")
            with mock.patch.object(Path, "open", side_effect=OSError(28, "No space left on device")):
                host_admin.record("chefe", "limpar", "concluído")
            with audit.open("a") as fh:
                fh.write('{"at": "20')
            self.assertEqual([e["status"] for e in host_admin.audit()], ["pedido"])


if __name__ == "__main__":
    unittest.main()
