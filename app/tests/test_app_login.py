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

    def test_pgadmin_recebe_email_derivado_do_usuario(self):
        env = app_login.secret_env("pgadmin", "segredo-x", "admin")
        self.assertIn(("PGADMIN_DEFAULT_PASSWORD", "segredo-x", True), [(e.name, e.value, e.secret) for e in env])
        self.assertIn(("PGADMIN_DEFAULT_EMAIL", "admin@verticelab.local", False), [(e.name, e.value, e.secret) for e in env])

    def test_usuario_com_arroba_vira_o_proprio_email(self):
        self.assertEqual(app_login.login_email("jeferson@exemplo.com"), "jeferson@exemplo.com")

    def test_pgadmin_sem_usuario_recusa(self):
        with self.assertRaises(ValueError):
            app_login.secret_env("pgadmin", "segredo-x", "")

    def test_app_sem_suporte_e_senha_vazia_recusam(self):
        with self.assertRaises(ValueError):
            app_login.secret_env("homebox", "x")
        with self.assertRaises(ValueError):
            app_login.secret_env("grafana", "")

    def test_senha_nao_aparece_no_arquivo_de_exemplo(self):
        opts = app_options.Options(env=app_login.secret_env("code-server", "segredo-x"))
        self.assertNotIn("segredo-x", app_options.env_example(opts))
        self.assertIn("PASSWORD=\n", app_options.env_example(opts))

    def test_vikunja_nao_recebe_senha_por_variavel_e_tem_url_interna(self):
        self.assertTrue(app_login.supports("vikunja"))
        self.assertEqual(app_login.secret_env("vikunja", "segredo-x", "admin"), [])
        self.assertEqual(app_login.register_url("vikunja"), "http://vikunja:3456/api/v1/register")

    def test_modo_atual_vem_das_variaveis_do_app(self):
        self.assertEqual(app_login.mode_of("grafana", ["GF_SECURITY_ADMIN_PASSWORD"]), "panel")
        self.assertEqual(app_login.mode_of("grafana", ["OUTRA"]), "own")
        self.assertEqual(app_login.mode_of("vikunja", []), "own")

    def test_padrao_e_login_proprio(self):
        self.assertEqual(app_options.Options().login_mode, "own")


if __name__ == "__main__":
    unittest.main()
