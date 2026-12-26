"""python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import app_backup
import app_folders
import kopia


def container(name, project="", mounts=(), state="running", depends="", network="", service=""):
    labels = {"com.docker.compose.project": project, "com.docker.compose.service": service or name} if project else {}
    if depends:
        labels["com.docker.compose.depends_on"] = depends
    return {
        "Id": f"id-{name}", "Names": [f"/{name}"], "Labels": labels, "State": state, "Image": "img",
        "HostConfig": {"NetworkMode": network},
        "Mounts": [
            {"Type": "volume", "Name": source, "Source": f"/var/lib/docker/volumes/{source}/_data", "Destination": dest, "RW": rw}
            if not source.startswith("/") else {"Type": "bind", "Source": source, "Destination": dest, "RW": rw}
            for source, dest, rw in mounts
        ],
    }


class FoldersTest(unittest.TestCase):
    def test_reads_what_is_really_mounted(self):
        found = app_folders.folders("arr", [
            container("sonarr", "arr", [("/opt/homelab/arr", "/config", True), ("/etc/localtime", "/etc/localtime", False), ("/srv", "/host", True)]),
            container("radarr", "arr", [("/opt/homelab/arr/radarr", "/config", True), ("a" * 64, "/dados", True)]),
        ])
        self.assertEqual([f["path"] for f in found], ["/opt/homelab/arr", f"/var/lib/docker/volumes/{'a' * 64}/_data"])
        self.assertTrue(found[1]["anonymous"])

    def test_shared_folder_says_with_whom(self):
        apps = [container("a", "a", [("/dados/fotos", "/f", True)]), container("b", "b", [("/dados/fotos/2026", "/f", False)]),
                container("verticelab-kopia", "verticelab", [("/dados/fotos", "/f", False)])]
        self.assertEqual(app_folders.folders("a", apps)[0]["shared_with"], ["b"])

    def test_layer_files_ignores_noise_and_mounts(self):
        changes = [{"Path": p, "Kind": 1} for p in
                   ("/app", "/app/data", "/app/data/gotify.db", "/tmp/x", "/etc/passwd", "/root/.cache/y", "/data", "/app/run.pid")]
        self.assertEqual(app_folders.layer_files(changes, ["/data"]), ["/app/data/gotify.db"])


class PauseTest(unittest.TestCase):
    def test_database_starts_first_and_writers_stop_together(self):
        apps = [
            container("web", "x", [("/d/x", "/data", True)], depends="db:service_healthy:false"),
            container("db", "x", [("/d/db", "/var/lib/postgresql/data", True)]),
            container("sync", "sync", [("/d/x", "/sync", True)]),
            container("leitor", "leitor", [("/d/x", "/ler", False)]),
            container("parado", "x", state="exited"),
        ]
        self.assertEqual([c["Names"][0] for c in app_folders.to_pause("x", ["/d/x"], apps)], ["/db", "/web", "/sync"])

    def test_network_users_stop_and_return_after_the_owner(self):
        apps = [container("torrent", "t", network="container:id-vpn"), container("vpn", "vpn")]
        self.assertEqual([c["Names"][0] for c in app_folders.to_pause("vpn", [], apps)], ["/vpn", "/torrent"])


class MatchTest(unittest.TestCase):
    def folder(self, key, source, service, dest):
        return {"key": key, "kind": "bind", "source": source, "uses": [{"service": service, "dest": dest}]}

    def test_follows_the_path_inside_the_app_then_the_folder(self):
        old = [self.folder("1", "/a", "web", "/data"), self.folder("2", "/b", "web", "/data2")]
        now = [self.folder("9", "/novo", "web", "/data"), self.folder("2", "/b", "web", "/app/data2")]
        pairs, missing = app_folders.match(old, now)
        self.assertEqual([(a["key"], b["key"]) for a, b in pairs], [("1", "9"), ("2", "2")])
        self.assertEqual(missing, [])

    def test_folder_without_a_place_is_reported(self):
        pairs, missing = app_folders.match([self.folder("1", "/a", "web", "/data")], [self.folder("2", "/b", "db", "/x")])
        self.assertEqual((pairs, len(missing)), ([], 1))


class ScheduleTest(unittest.TestCase):
    def state(self, frequency, attempted):
        return {"settings": {"hour": 3, "timezone": "America/Sao_Paulo"}, "apps": {"x": {"frequency": frequency, "attempted_at": attempted.timestamp()}}}

    def test_daily_uses_the_local_hour(self):
        attempted = datetime(2026, 12, 25, 20, 0, tzinfo=timezone.utc)
        before, after = datetime(2026, 12, 26, 5, 59, tzinfo=timezone.utc), datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc)
        self.assertEqual(app_backup.due(self.state("daily", attempted), before), [])
        self.assertEqual(app_backup.due(self.state("daily", attempted), after), ["x"])
        self.assertEqual(app_backup.due(self.state("off", attempted), after), [])

    def test_weekly_runs_on_sunday(self):
        slot = app_backup.last_slot("weekly", 3, "America/Sao_Paulo", datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc))
        self.assertEqual((slot.weekday(), slot.day, slot.hour), (6, 20, 3))


class SpaceTest(unittest.TestCase):
    def check(self, total, free, saved=()):
        app_backup._check_space(mock.Mock(available=lambda: free), "x", total, [{"size": s} for s in saved])

    def test_refuses_what_does_not_fit(self):
        gib = 1024**3
        self.check(10 * gib, 12 * gib)
        self.check(10 * gib, 2 * gib, saved=[10 * gib])
        for total, free in ((10 * gib, 10 * gib), (None, 100 * gib)):
            with self.assertRaises(app_backup.BackupError):
                self.check(total, free)


class StateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(app_backup, "STATE_FILE", Path(tmp.name) / "s.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_failure_keeps_the_last_good_backup(self):
        app_backup._update_app("x", last_ok={"at": "ontem"})
        with mock.patch.object(app_backup, "_backup", side_effect=app_backup.BackupError("sem espaço")):
            with self.assertRaises(app_backup.BackupError):
                app_backup.run_backup("x", "manual")
        view = app_backup.summary("x")
        self.assertEqual((view["last"]["state"], view["last_ok"]), ("failed", {"at": "ontem"}))

    def test_warning_is_not_a_good_backup(self):
        with mock.patch.object(app_backup, "_backup", return_value=({"id": "1", "size": 1}, "incompleto")):
            app_backup.run_backup("x", "manual")
        self.assertIsNone(app_backup.summary("x")["last_ok"])

    def test_half_restored_app_stays_stopped(self):
        app_backup._update(lambda s: s.update(journal={"app": "x", "stopped": ["1"], "undo": {"root": "k", "folders": []}}))
        with mock.patch.object(app_backup, "_start") as start:
            self.assertEqual(app_backup._resume(), [])
        start.assert_not_called()

    def test_key_file_is_private_and_not_in_the_overview(self):
        app_backup._update(lambda s: s["settings"].update(password="segredo"))
        self.assertEqual(app_backup.STATE_FILE.stat().st_mode & 0o777, 0o600)
        with mock.patch.object(app_backup, "_containers", return_value=[]):
            self.assertNotIn("segredo", str(app_backup.overview()))

    def test_backup_folder_cannot_hold_app_data(self):
        for bad in ("/", "/mnt", "/etc/x", "/srv/stacks/a", "/mnt/../srv/stacks"):
            with self.assertRaises(ValueError):
                app_backup.update_settings(3, "America/Sao_Paulo", bad)


class KopiaTest(unittest.TestCase):
    def test_common_errors_are_explained(self):
        self.assertIn("sem espaço", kopia._reason("write: no space left on device"))
        self.assertIn("chave", kopia._reason("open: invalid repository password"))


if __name__ == "__main__":
    unittest.main()
