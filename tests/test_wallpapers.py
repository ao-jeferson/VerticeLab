"""Rodar na raiz: python -m unittest discover tests"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import wallpapers as wp  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32


class WallpapersTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        wp.DIR = Path(self.tmp.name) / "wallpapers"

    def refused(self, data, status):
        with self.assertRaises(wp.WallpaperError) as ctx:
            wp.add("ana", "x", data)
        self.assertEqual(ctx.exception.status, status)

    def test_salva_e_so_o_dono_ve(self):
        item = wp.add("ana", "Praia\n", PNG)
        self.assertEqual(item["name"], "Praia")
        self.assertEqual([i["id"] for i in wp.list_for("ana")], [item["id"]])
        self.assertEqual(wp.list_for("beto"), [])
        self.assertIsNone(wp.find("beto", item["id"]))
        self.assertEqual(wp.find("ana", item["id"])[1], "image/png")
        self.assertEqual(wp.remove("beto", item["id"]), 0)
        self.assertEqual(wp.remove("ana", item["id"]), 1)
        self.assertEqual(list(wp.DIR.glob("*.png")), [])

    def test_recusa_tipo_tamanho_e_quantidade(self):
        self.refused(b"<svg xmlns='http://www.w3.org/2000/svg'/>", 415)
        self.refused(PNG + b"0" * wp.MAX_BYTES, 413)
        for _ in range(wp.MAX_PER_USER):
            wp.add("ana", "x", PNG)
        self.refused(PNG, 409)
        wp.add("beto", "x", PNG)
        self.assertEqual(wp.remove("ana"), wp.MAX_PER_USER)
        self.assertEqual(len(wp.list_for("beto")), 1)

    def test_chave_desconhecida_nao_vira_caminho(self):
        self.assertIsNone(wp.find("ana", "../auth"))


if __name__ == "__main__":
    unittest.main()
