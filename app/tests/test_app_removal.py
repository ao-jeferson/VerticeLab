"""Rodar em app/: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app_removal  # noqa: E402
import host_helper  # noqa: E402


class DataDirTest(unittest.TestCase):
    def test_so_a_pasta_do_app(self):
        self.assertEqual(app_removal.data_dir("it-tools"), "/srv/stacks/it-tools")

    def test_recusa_plataforma_e_caminhos(self):
        for name in ("komodo", "kopia", "stacks", "", ".", "..", "../etc", "a/b", "-rf", "A", "a\n"):
            with self.subTest(name), mock.patch.object(host_helper, "run") as run:
                with self.assertRaises(ValueError):
                    app_removal.delete_data(name)
                run.assert_not_called()

    def test_falha_do_rm_vira_erro(self):
        with mock.patch.object(host_helper, "run", return_value=host_helper.Result(1, "", "negado")):
            with self.assertRaisesRegex(RuntimeError, "negado"):
                app_removal.delete_data("a1")


if __name__ == "__main__":
    unittest.main()
