"""Login único (SSO) com Authelia: hash no Python, publish do app e plano/aplicação.

python3 -m unittest tests.test_sso_authelia
"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import auth as authn  # noqa: E402
import authelia_sso  # noqa: E402
import main  # noqa: E402

HASH_RE = re.compile(r"^\$scrypt\$ln=14,r=8,p=1\$[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}$")


class HashAuthelia(unittest.TestCase):
    def test_formato_go_crypt_e_verificacao(self):
        stored = authn.authelia_scrypt_hash("senha-de-teste")
        self.assertRegex(stored, HASH_RE)
        self.assertTrue(authn.verify_authelia_hash("senha-de-teste", stored))
        self.assertFalse(authn.verify_authelia_hash("outra", stored))
        self.assertFalse(authn.verify_authelia_hash("senha-de-teste", "lixo"))

    def _store(self, tmp):
        return mock.patch.multiple(
            authn,
            AUTH_FILE=Path(tmp) / "auth.json",
            SESSIONS_FILE=Path(tmp) / "sessions.json",
            PENDING_FILE=Path(tmp) / "pendente.json",
            FAILURES_FILE=Path(tmp) / "falhas.json",
        )

    def test_login_criacao_e_troca_geram_o_hash(self):
        with tempfile.TemporaryDirectory() as tmp, self._store(tmp):
            authn.ensure_auth_store()
            authn.create_first_admin("jef", "senha-um", "pt-BR")
            user = authn.get_user("jef")
            self.assertRegex(user["authelia_hash"], HASH_RE)
            self.assertTrue(authn.verify_authelia_hash("senha-um", user["authelia_hash"]))

            authn.create_user("ana", "senha-ana", "user")
            self.assertTrue(authn.verify_authelia_hash("senha-ana", authn.get_user("ana")["authelia_hash"]))

            # Conta antiga sem hash: nasce no login com sucesso, não no falho.
            store = json.loads(authn.AUTH_FILE.read_text())
            del store["users"]["ana"]["authelia_hash"]
            authn.AUTH_FILE.write_text(json.dumps(store))
            self.assertIsNone(authn.check_credentials("ana", "errada"))
            self.assertNotIn("authelia_hash", authn.get_user("ana"))
            self.assertIsNotNone(authn.check_credentials("ana", "senha-ana"))
            self.assertTrue(authn.verify_authelia_hash("senha-ana", authn.get_user("ana")["authelia_hash"]))

            authn.change_password("jef", "senha-um", "senha-dois", None)
            self.assertTrue(authn.verify_authelia_hash("senha-dois", authn.get_user("jef")["authelia_hash"]))
            ready, missing = authn.authelia_users()
            self.assertEqual([name for name, _h, _a in ready], ["ana", "jef"])
            self.assertEqual(missing, [])


class PublishAuthelia(unittest.TestCase):
    def _compose(self, app_id="authelia", domain="exemplo.com.br", **kw):
        req = main.PublishRequest(app_id=app_id, image=f"{app_id}/x:latest", port=9091, auth_mode="auth", **kw)
        with mock.patch.object(main, "DOMAIN", domain), \
                mock.patch.object(main, "_data_folders", return_value=["/etc/authelia"] if app_id == "authelia" else ["/data"]), \
                mock.patch.object(main, "_kept_mounts", return_value={}), \
                mock.patch.object(main, "_data_root", return_value="/srv/stacks"), \
                mock.patch.object(main, "_app_details", return_value={}):
            return main._build_app_compose(req)

    def test_authelia_nasce_em_auth_criando_o_middleware_sem_se_proteger(self):
        compose = self._compose()
        self.assertIn("Host(`auth.exemplo.com.br`)", compose)
        self.assertIn("traefik.http.middlewares.authelia.forwardauth.address=http://authelia:9091/api/authz/forward-auth", compose)
        self.assertIn("forwardauth.trustForwardHeader=true", compose)
        self.assertIn("authResponseHeaders=Remote-User,Remote-Groups,Remote-Email,Remote-Name", compose)
        self.assertIn("/srv/stacks/authelia/authelia:/etc/authelia", compose)
        self.assertIn("- proxy", compose)
        self.assertNotIn("routers.authelia.middlewares=authelia@docker", compose)

    def test_app_comum_continua_protegido_e_sem_dominio_nao_quebra(self):
        self.assertIn("routers.wiki.middlewares=authelia@docker", self._compose("wiki"))
        sem = self._compose(domain="")
        self.assertNotIn("forwardauth.address", sem)
        self.assertIn("/srv/stacks/authelia/authelia:/etc/authelia", sem)


class PlanoEAplicacao(unittest.TestCase):
    USERS = [("jef", "$scrypt$ln=14,r=8,p=1$c2FsdA$aGFzaA", True)]

    def test_sem_dominio_real_nada_muda(self):
        for env in ("", "DOMAIN=\n", "DOMAIN=seudominio.com\n"):
            self.assertIsNone(authelia_sso.build_plan("/srv/stacks/authelia/authelia", env, "", "", self.USERS))

    def test_diff_mascarado_e_segredos_so_no_env(self):
        plan = authelia_sso.build_plan(
            "/srv/stacks/authelia/authelia", "DOMAIN=exemplo.com.br\n", "", "", self.USERS)
        shown = "".join(old + new for _path, old, new in plan.files)
        self.assertNotIn("$scrypt$", shown)
        for _key, value in plan.env_updates:
            self.assertNotIn(value, shown)
        keys = [key for key, _value in plan.env_updates]
        self.assertIn("VERTICELAB_PROXY_SECRET", keys)
        self.assertFalse(plan.sso_on)
        self.assertIn("auth.exemplo.com.br", plan.real_configuration)

    def test_apply_grava_so_no_diretorio_do_authelia_e_no_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "authelia" / "authelia"
            infra = root / "infra"
            infra.mkdir()
            (infra / ".env").write_text("DOMAIN=exemplo.com.br\n")
            plan = authelia_sso.build_plan(str(directory), "DOMAIN=exemplo.com.br\n", "", "", self.USERS)
            authelia_sso.apply_plan(str(directory), str(infra), plan)
            self.assertTrue((directory / "configuration.yml").is_file())
            self.assertTrue((directory / "users_database.yml").is_file())
            self.assertEqual(oct((directory / "users_database.yml").stat().st_mode)[-3:], "600")
            env = (infra / ".env").read_text()
            self.assertIn("VERTICELAB_PROXY_SECRET=", env)
            self.assertIn("DOMAIN=exemplo.com.br", env)
            self.assertFalse((root / "configuration.yml").exists())

    def test_caminho_recusa_traversal_relativo_e_symlink(self):
        for bad in ("", "relativo/authelia", "/srv/../etc/authelia", "/", "/authelia"):
            with self.subTest(bad), self.assertRaises(ValueError):
                authelia_sso.validate_authelia_dir(bad)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            directory = root / "authelia" / "authelia"
            directory.mkdir(parents=True)
            fora = root / "fora.yml"
            fora.write_text("intacto")
            (directory / "configuration.yml").symlink_to(fora)
            infra = root / "infra"
            infra.mkdir()
            plan = authelia_sso.build_plan(str(directory), "DOMAIN=exemplo.com.br\n", "", "", self.USERS)
            with self.assertRaises(ValueError):
                authelia_sso.apply_plan(str(directory), str(infra), plan)
            self.assertEqual(fora.read_text(), "intacto")


class RotasDoPlano(unittest.TestCase):
    def test_plano_sem_dominio_e_apply_desligado(self):
        with mock.patch.object(main, "_require_admin", return_value={"username": "jef"}), \
                mock.patch.object(main, "DOMAIN", ""), \
                mock.patch.dict(os.environ, {"VERTICELAB_HOST_INFRA": "", "VL_AUTHELIA_APPLY": ""}):
            plan = main.authelia_plan(None)
            self.assertEqual(plan["status"], "sem_dominio")
            with self.assertRaises(main.HTTPException) as ctx:
                main.authelia_apply(main.AutheliaApplyRequest(confirm=True), None)
            self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
