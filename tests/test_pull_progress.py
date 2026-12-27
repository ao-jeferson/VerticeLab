"""python -m unittest discover -s tests"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import app_backup
import app_update


class FakeApi:
    def __init__(self, lines):
        self.lines = lines

    def pull(self, *args, **kwargs):
        return iter(self.lines)


class FakeClient:
    def __init__(self, lines):
        self.api = FakeApi(lines)


class PullProgressTest(unittest.TestCase):
    def run_pull(self, lines):
        seen = []
        with mock.patch.object(app_backup, "progress", side_effect=seen.append):
            app_update._pull(FakeClient(lines), "ghcr.io/acme/app@sha256:" + "a" * 64)
        return seen

    def test_reports_bytes_across_layers_and_stops_at_99_until_done(self):
        lines = [
            {"id": "l1", "status": "Downloading", "progressDetail": {"current": 50, "total": 100}},
            {"id": "l2", "status": "Downloading", "progressDetail": {"current": 0, "total": 300}},
            {"id": "l1", "status": "Download complete", "progressDetail": {"current": 100, "total": 100}},
            {"id": "l2", "status": "Downloading", "progressDetail": {"current": 300, "total": 300}},
            {"id": "l3", "status": "Already exists"},
        ]
        seen = self.run_pull(lines)
        self.assertEqual(seen[0], 50)  # Só a primeira camada tem tamanho até agora.
        self.assertEqual(seen[1], 12)  # 50 de 400 bytes, com a segunda camada conhecida.
        self.assertEqual(seen[-2], 99)  # Todos os bytes baixados, mas o pull ainda não acabou.
        self.assertIsNone(seen[-1])  # Ao fim, a porcentagem sai.

    def test_no_totals_means_no_number(self):
        seen = self.run_pull([{"status": "Pulling fs layer"}, {"id": "l1", "status": "Waiting"}])
        self.assertEqual(seen, [None])

    def test_error_line_still_raises(self):
        with self.assertRaises(app_update.UpdateError):
            self.run_pull([{"error": "manifest unknown"}])


if __name__ == "__main__":
    unittest.main()
