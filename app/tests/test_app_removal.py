"""Rodar em app/: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app_removal  # noqa: E402
import host_helper  # noqa: E402
import komodo_setup  # noqa: E402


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

    def test_apaga_a_pasta_do_komodo_junto_e_so_os_volumes_do_app(self):
        with mock.patch.object(host_helper, "run", return_value=host_helper.Result(0, "", "")) as run, \
                mock.patch.object(app_removal.docker, "from_env") as env:
            app_removal.delete_data("a1", {"v1"})
        self.assertEqual(run.call_args.args[0][-2:], ["/srv/stacks/a1", "/srv/stacks/stacks/a1"])
        env().volumes.get.assert_called_once_with("v1")

    def test_volume_externo_nao_entra(self):
        anonymous = "a" * 64
        container = mock.Mock(attrs={"Mounts": [
            {"Type": "volume", "Name": anonymous}, {"Type": "volume", "Name": "compartilhado"}, {"Type": "bind", "Source": "/srv"},
        ]})
        with mock.patch.object(app_removal.docker, "from_env") as env:
            env().volumes.list.return_value = []
            env().containers.list.return_value = [container]
            self.assertEqual(app_removal.app_volumes("a1"), {anonymous})


class PruneTest(unittest.TestCase):
    def test_so_repete_falha_de_limpeza(self):
        def update(stderr, success=False):
            return {"success": success, "target": {"id": "s"}, "logs": [{"success": success, "stderr": stderr}]}
        self.assertTrue(komodo_setup.interrupted_by_prune(update('lease "123": lease does not exist: not found')))
        self.assertFalse(komodo_setup.interrupted_by_prune(update("manifest unknown")))
        self.assertFalse(komodo_setup.interrupted_by_prune(update("lease does not exist", True)))


if __name__ == "__main__":
    unittest.main()
