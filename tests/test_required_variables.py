"""Variáveis que o compose exige: a Loja pede antes de publicar."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402
import compose_check  # noqa: E402
import main  # noqa: E402


class RequiredVariablesTest(unittest.TestCase):
    def check(self, env=(), saved=(), **extra):
        req = main.PublishRequest(app_id="ollama", image="ollama/ollama:latest", port=11434, auth_mode="public",
                                  with_postgres=True, options={"env": list(env)}, **extra)
        side = {"side_effect": saved} if isinstance(saved, Exception) else {"return_value": set(saved)}
        with mock.patch.object(main.komodo_setup, "stack_variables", **side), mock.patch.object(main, "DOMAIN", "a.com"), \
                mock.patch.object(compose_check, "_compose_error", return_value=""):
            return main._check_compose(req, main._build_app_compose(req))

    def test_regras_do_compose(self):
        text = 'a: "${A:?x} ${B?} $C ${D} ${E:-1} ${F-} ${G:+x} $$H $${I}"\nb: ["${D:?}"]\n# ${J:?}\n'
        self.assertEqual(compose_check.variables(text), {"A": True, "B": True, "C": False, "D": True})

    def test_postgres_sem_senha_nao_publica(self):
        r = self.check()
        self.assertEqual(r["variables"], [{"name": "OLLAMA_DB_PASSWORD", "required": True}])
        self.assertIn("OLLAMA_DB_PASSWORD", r["errors"][0]["message"])

    def test_senha_digitada_ou_ja_no_komodo_basta(self):
        secret = {"name": "OLLAMA_DB_PASSWORD", "value": "x", "secret": True}
        self.assertEqual(self.check([secret])["errors"], [])
        self.assertEqual(self.check([{**secret, "value": ""}], {"OLLAMA_DB_PASSWORD"})["errors"], [])
        self.assertEqual(len(self.check([{**secret, "value": ""}])["errors"]), 1)

    def test_komodo_fora_do_ar_avisa_sem_impedir(self):
        r = self.check(saved=RuntimeError("x"))
        self.assertEqual(r["errors"], [])
        self.assertTrue(any("OLLAMA_DB_PASSWORD" in w["message"] for w in r["warnings"]))

    def test_valor_vazio_no_komodo_nao_conta(self):
        self.assertEqual(app_options.filled_names("A=1\nB=\nC=''\n- D: x\n# E=1\n"), {"A", "D"})


if __name__ == "__main__":
    unittest.main()
