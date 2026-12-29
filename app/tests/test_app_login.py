"""Rodar em app/: python -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app_login  # noqa: E402
import app_options  # noqa: E402


class LoginIntegradoTest(unittest.TestCase):
    def test_so_os_cinco_apps_da_lista_aceitam(self):
        self.assertEqual(set(app_login.LOGIN_VARS), {"grafana", "code-server", "pgadmin"})
        self.assertFalse(app_login.supports("homebox"))

    def test_senha_vai_como_secreta_so_nas_variaveis_do_app(self):
        env = app_login.secret_env("grafana", "segredo-x")
        self.assertEqual([(e.name, e.value, e.secret) for e in env], [("GF_SECURITY_ADMIN_PASSWORD", "segredo-x", True)])

    def test_app_sem_suporte_e_senha_vazia_recusam(self):
        with self.assertRaises(ValueError):
            app_login.secret_env("homebox", "x")
        with self.assertRaises(ValueError):
            app_login.secret_env("grafana", "")

    def test_senha_nao_aparece_no_arquivo_de_exemplo(self):
        opts = app_options.Options(env=app_login.secret_env("code-server", "segredo-x"))
        self.assertNotIn("segredo-x", app_options.env_example(opts))
        self.assertIn("PASSWORD=\n", app_options.env_example(opts))

    def test_padrao_e_login_proprio(self):
        self.assertEqual(app_options.Options().login_mode, "own")


if __name__ == "__main__":
    unittest.main()
