"""Atalhos externos: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import shortcuts  # noqa: E402


class Shortcuts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patcher = mock.patch.object(shortcuts, "FILE", Path(tmp.name) / "novo" / "shortcuts.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_guarda_e_remove(self):
        item = shortcuts.add("  NAS  da sala ", "192.168.0.20:8080")
        self.assertEqual(shortcuts.read(), [{"id": item["id"], "name": "NAS da sala", "url": "http://192.168.0.20:8080"}])
        self.assertEqual(shortcuts.remove(item["id"]), "NAS da sala")
        self.assertEqual(shortcuts.read(), [])
        with self.assertRaises(KeyError):
            shortcuts.remove(item["id"])

    def test_recusa_o_que_nao_e_endereco_web(self):
        for url in ("", "javascript:alert(1)", "javascript://x/%0aalert(1)", "ftp://nas", "http://", "http://a b", "http://nas:porta", 'http://a"b'):
            with self.assertRaises(ValueError, msg=url):
                shortcuts.add("x", url)
        with self.assertRaises(ValueError):
            shortcuts.add(" ", "http://nas")


if __name__ == "__main__":
    unittest.main()
