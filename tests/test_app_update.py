"""python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import app_update
import image_ref
import registry


class TagsTest(unittest.TestCase):
    def test_same_major_and_next_major(self):
        tags = ["28.0.1", "28.0.9", "29.0.0", "29.0.4", "30.0.0", "28.1.0-rc1", "latest", "20260101"]
        self.assertEqual(registry.newer_tags("28.0.1", tags), ("28.0.9", "29.0.4"))

    def test_keeps_the_variant(self):
        self.assertEqual(registry.newer_tags("16.2-alpine", ["16.3", "16.4-alpine", "16.10-alpine"]), ("16.10-alpine", ""))

    def test_year_is_not_a_major(self):
        self.assertEqual(registry.newer_tags("2024.12.1", ["2025.1.0"]), ("2025.1.0", ""))

    def test_latest_has_nothing_to_compare(self):
        self.assertEqual(registry.newer_tags("latest", ["1.0", "2.0"]), ("", ""))

    def test_parse(self):
        for ref, host, path, tag in (("nginx", "docker.io", "library/nginx", "latest"), ("a/b:1", "docker.io", "a/b", "1"),
                                     ("ghcr.io/a/b:v1@sha256:x", "ghcr.io", "a/b", "v1"), ("localhost:5000/a", "localhost:5000", "a", "latest")):
            image = image_ref.parse(ref)
            self.assertEqual((image["host"], image["path"], image["tag"]), (host, path, tag))
        self.assertTrue(registry.is_database("postgres:16") and registry.is_database("ghcr.io/x/pgvector:1"))


class AutoTest(unittest.TestCase):
    def setUp(self):
        minor = {"tag": "1.1", "digest": "sha256:n"}
        self.saved = {"auto": True, "attempted_at": 0, "services": [{"service": "web", "image": "x/web", "tag": "1.0", "minor": minor, "major": None}]}

    def test_only_near_the_hour_and_once(self):
        self.assertTrue(app_update.auto_due(self.saved, 1000, 1060))
        self.assertFalse(app_update.auto_due(self.saved, 1000, 1000 + app_update.AUTO_WINDOW))
        self.assertFalse(app_update.auto_due({**self.saved, "attempted_at": 1010}, 1000, 1060))
        self.assertFalse(app_update.auto_due({**self.saved, "auto": False}, 1000, 1060))

    def test_skips_ignored_failed_and_major(self):
        for key in ("ignored", "failed"):
            self.assertFalse(app_update.auto_due({**self.saved, key: ["x/web:1.1@sha256:n"]}, 1000, 1060))
        only_major = [{**self.saved["services"][0], "minor": None, "major": {"tag": "2.0", "digest": "sha256:m"}}]
        self.assertFalse(app_update.auto_due({**self.saved, "services": only_major}, 1000, 1060))


class FinishTest(unittest.TestCase):
    """O que foi decidido depois do deploy, sem Docker."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.git = mock.Mock(**{"wait.return_value": "", "go_back.return_value": "", "answers.return_value": True})
        self.wait_up = mock.Mock(return_value="")
        self.put_back = mock.Mock(side_effect=lambda app, backup, redeploy: redeploy())
        self.changed = mock.Mock(return_value=True)
        for target, name, value in (
            (app_update, "STATE_FILE", Path(folder.name) / "u.json"), (app_update, "_git", self.git), (app_update, "_log", mock.Mock()),
            (app_update, "check", mock.Mock()), (app_update, "_changed", self.changed),
            (app_update.app_backup, "wait_up", self.wait_up), (app_update.app_backup, "put_back", self.put_back),
        ):
            patch = mock.patch.object(target, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        self.record = {"app": "web", "actor": "a", "commit": "c", "deploy": "d", "problem": "", "undoing": "", "backup": {"id": "b"},
                       "ids": [], "idle": [], "answered": True, "refs": ["x/web:1.1@sha256:n"], "change": "1.0 para 1.1"}

    def finish(self, **values):
        app_update._finish({**self.record, **values})
        state = app_update._load()
        self.assertIsNone(state["running"])
        return state["apps"]["web"]

    def test_good_version_stays(self):
        self.assertEqual(self.finish()["last"]["state"], "ok")
        self.git.go_back.assert_not_called()

    def test_bad_version_goes_back_with_the_data(self):
        self.wait_up.side_effect = ["web parou", ""]
        saved = self.finish()
        self.assertEqual((saved["last"]["state"], saved["failed"]), ("reverted", self.record["refs"]))
        self.put_back.assert_called_once()

    def test_data_untouched_when_the_new_version_never_ran(self):
        self.changed.return_value = False
        self.assertEqual(self.finish(problem="Komodo fora do ar")["last"]["state"], "reverted")
        self.put_back.assert_not_called()
        self.git.go_back.assert_called_once()

    def test_says_when_it_could_not_go_back(self):
        self.git.go_back.return_value = "sem Komodo"
        last = self.finish(problem="x")["last"]
        self.assertEqual(last["state"], "failed")
        self.assertIn("sem Komodo", last["message"])


if __name__ == "__main__":
    unittest.main()
