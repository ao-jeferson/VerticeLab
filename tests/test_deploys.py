"""Deploys em andamento: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from deploys import DeployTracker  # noqa: E402


class Tracker(unittest.TestCase):
    def setUp(self):
        self.done = set()
        self.now = 0.0
        self.tracker = DeployTracker(self.done.__contains__, limit=600, clock=lambda: self.now)

    def test_marca_so_o_app_enquanto_prepara(self):
        with self.tracker.preparing("gitea"):
            self.assertTrue(self.tracker.is_running("gitea"))
            self.assertFalse(self.tracker.is_running("jellyfin"))
        self.assertFalse(self.tracker.is_running("gitea"))

    def test_falha_antes_do_pedido_desmarca(self):
        with self.assertRaises(RuntimeError):
            with self.tracker.preparing("gitea"):
                raise RuntimeError("push recusado")
        self.assertFalse(self.tracker.is_running("gitea"))

    def test_segue_ate_o_komodo_terminar(self):
        with self.tracker.preparing("gitea"):
            self.tracker.requested("gitea", "u1")
        self.assertTrue(self.tracker.is_running("gitea"))
        self.done.add("u1")
        self.assertFalse(self.tracker.is_running("gitea"))

    def test_deploy_mais_novo_vale_no_lugar_do_anterior(self):
        self.tracker.requested("gitea", "u1")
        self.tracker.requested("gitea", "u2")
        self.done.add("u1")
        self.assertTrue(self.tracker.is_running("gitea"))

    def test_desiste_de_esperar_depois_do_limite(self):
        self.tracker.requested("gitea", "u1")
        self.now = 601
        self.assertFalse(self.tracker.is_running("gitea"))


if __name__ == "__main__":
    unittest.main()
