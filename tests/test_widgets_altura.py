"""Altura do widget no Início: automática (0) ou entre o mínimo e o máximo, por conta."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import home_widgets  # noqa: E402


class AlturaDoWidget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patch = mock.patch.object(home_widgets, "FILE", Path(self.tmp.name) / "w.json")
        patch.start()
        self.addCleanup(patch.stop)
        self.widget = home_widgets.add("ana", "notes", "Notas")

    def tearDown(self):
        self.tmp.cleanup()

    def test_salva_e_volta_a_automatica(self):
        item = home_widgets.set_height("ana", self.widget["id"], 320)
        self.assertEqual(item["height"], 320)
        item = home_widgets.set_height("ana", self.widget["id"], 0)
        self.assertNotIn("height", item)

    def test_recusa_fora_da_faixa(self):
        for value in (1, home_widgets.MIN_HEIGHT - 1, home_widgets.MAX_HEIGHT + 1, -5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                home_widgets.set_height("ana", self.widget["id"], value)

    def test_altura_e_por_conta(self):
        other = home_widgets.add("bia", "clock")
        home_widgets.set_height("ana", self.widget["id"], 300)
        self.assertNotIn("height", home_widgets.get("bia", other["id"]))


if __name__ == "__main__":
    unittest.main()
