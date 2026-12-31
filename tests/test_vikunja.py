"""Tarefas do Vikunja no Início: python3 -m unittest discover tests"""
import asyncio
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import vikunja  # noqa: E402


class Parse(unittest.TestCase):
    def test_project_url(self):
        self.assertEqual(vikunja.parse_project("https://vik.exemplo.com/projects/3/views/1"), ("https://vik.exemplo.com", "3"))

    def test_other_urls_refused(self):
        for bad in ("https://vik.exemplo.com/tasks/9", "ftp://x/projects/3", "javascript:/projects/1"):
            with self.assertRaises(vikunja.VikunjaError):
                vikunja.parse_project(bad)

    def test_zero_date_is_no_due(self):
        self.assertIsNone(vikunja._due("0001-01-01T00:00:00Z"))
        self.assertEqual(vikunja._due("2026-12-31T10:00:00Z"), "2026-12-31")


class Tasks(unittest.TestCase):
    def test_missing_token(self):
        with mock.patch.object(vikunja, "_cache", {}), mock.patch.object(vikunja.credentials, "reveal", return_value=""):
            with self.assertRaises(vikunja.VikunjaError):
                asyncio.run(vikunja.tasks("https://vik.exemplo.com/projects/3"))


if __name__ == "__main__":
    unittest.main()
