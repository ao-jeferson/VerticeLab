"""python -m unittest discover -s tests (dentro de app/)."""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import bcrypt
import docker
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import admin_sync
import auth
import infra_apply

RealClient = httpx.Client


USER = "jef"  # administrador principal digitado no assistente


class FakeKomodo:
    """Só o que a sincronização usa da API 1.19: login local, GetUser, UpdateUserUsername,
    UpdateUserPassword e CreateApiKey. O usuário começa como o da instalação (admin)."""

    def __init__(self, password, name="admin"):
        self.password, self.name, self.updates = password, name, 0

    def __call__(self, request):
        import json
        body = json.loads(request.content)
        if request.url.path == "/auth/LoginLocalUser":
            ok = body["username"] == self.name and body["password"] == self.password
            return httpx.Response(200, json={"jwt": "j"}) if ok else httpx.Response(401)
        by_key = request.headers.get("X-API-KEY") == "K"
        if not (by_key or request.headers.get("Authorization") == "j"):
            return httpx.Response(401)
        if body["type"] == "GetUser":
            return httpx.Response(200, json={"username": self.name})
        if body["type"] == "UpdateUserUsername":
            self.name, self.updates = body["params"]["username"], self.updates + 1
            return httpx.Response(200, json={})
        if body["type"] == "UpdateUserPassword":
            self.password, self.updates = body["params"]["password"], self.updates + 1
            return httpx.Response(200, json={})
        return httpx.Response(200, json={"key": "K", "secret": "S"})


class SyncTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.infra = Path(tmp.name)
        self.env = self.infra / ".env"
        self.env.write_text("KOPIA_USER=admin\nKOPIA_PASSWORD=velha\nKOMODO_INIT_ADMIN_PASSWORD=inicial\n")
        self.cmd = ["server", "start", "--htpasswd-file=/app/auth/htpasswd"]
        self.installed = {admin_sync.KOMODO_CONTAINER, admin_sync.KOPIA_CONTAINER}
        self.compose = mock.Mock(return_value=SimpleNamespace(returncode=0))
        self.komodo = FakeKomodo("inicial")
        # Código 0: repositório conectado sem a senha guardada.
        self.exec_run = mock.Mock(return_value=SimpleNamespace(exit_code=1))

        def get(name):
            if name not in self.installed:
                raise docker.errors.NotFound(name)
            return SimpleNamespace(attrs={"Config": {"Cmd": self.cmd}}, exec_run=self.exec_run)

        client = SimpleNamespace(containers=SimpleNamespace(get=get))
        for patch in (
            mock.patch.dict(os.environ, {"VERTICELAB_HOST_INFRA": tmp.name}),
            mock.patch.object(docker, "from_env", return_value=client),
            mock.patch.object(infra_apply, "run_compose", self.compose),
            mock.patch.object(admin_sync.httpx, "Client",
                              lambda **kw: RealClient(transport=httpx.MockTransport(self.komodo), **kw)),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def kopia_accepts(self, password):
        user, _, stored = (self.infra / "kopia/htpasswd").read_text().strip().partition(":")
        return user == "admin" and bcrypt.checkpw(password.encode()[:72], stored.encode())

    def test_first_sync_uses_install_password_and_creates_key(self):
        self.assertEqual(admin_sync.sync_admin_password(USER, "n$v# 'a"), [])
        self.assertEqual(self.komodo.password, "n$v# 'a")
        self.assertEqual(admin_sync.stored_komodo_credentials(), ("K", "S"))
        self.assertTrue(self.kopia_accepts("n$v# 'a"))
        self.assertEqual((self.infra / "kopia/htpasswd").stat().st_mode & 0o777, 0o600)
        self.assertNotIn("n$v#", self.env.read_text())
        self.assertNotIn("velha", self.env.read_text())

    def test_second_sync_changes_nothing(self):
        admin_sync.sync_admin_password(USER, "nova")
        self.compose.reset_mock()
        self.assertEqual(admin_sync.sync_admin_password(USER, "nova"), [])
        self.compose.assert_not_called()
        self.assertEqual(self.komodo.updates, 2)  # renomeia e troca a senha, uma vez

    def test_komodo_user_takes_the_typed_username(self):
        self.assertEqual(admin_sync.sync_admin_password(USER, "nova"), [])
        self.assertEqual(self.komodo.name, USER)
        self.assertEqual(self.komodo.password, "nova")

    def test_user_already_renamed_is_not_renamed_again(self):
        admin_sync.sync_admin_password(USER, "nova")
        self.komodo.updates = 0
        admin_sync.sync_admin_password(USER, "outra")
        self.assertEqual(self.komodo.name, USER)
        self.assertEqual(self.komodo.password, "outra")
        self.assertEqual(self.komodo.updates, 1)

    def test_recovery_uses_api_key_when_no_password_is_known(self):
        self.komodo.password = "desconhecida"
        admin_sync.write_setting("KOMODO_API_KEY", "K")
        admin_sync.write_setting("KOMODO_API_SECRET", "S")
        self.assertEqual(admin_sync.sync_admin_password(USER, "nova"), [])
        self.assertEqual(self.komodo.password, "nova")

    def test_key_of_another_user_is_not_used(self):
        self.komodo.password, self.komodo.name = "desconhecida", "outra"
        admin_sync.write_setting("KOMODO_API_KEY", "K")
        admin_sync.write_setting("KOMODO_API_SECRET", "S")
        warnings = admin_sync.sync_admin_password(USER, "nova")
        self.assertEqual(len(warnings), 1)
        self.assertIn("Komodo não sincronizado", warnings[0])
        self.assertEqual(self.komodo.password, "desconhecida")
        self.assertTrue(self.kopia_accepts("nova"))

    def test_not_installed_leaves_kopia_file_ready(self):
        self.installed = set()
        self.assertEqual(admin_sync.sync_admin_password(USER, "nova"), [])
        self.assertTrue(self.kopia_accepts("nova"))
        self.compose.assert_not_called()

    def test_old_container_is_recreated(self):
        admin_sync.sync_admin_password(USER, "nova")
        self.compose.reset_mock()
        self.cmd = ["server", "start", "--server-password=velha"]
        admin_sync.sync_admin_password(USER, "nova")
        self.compose.assert_called_once()

    def test_kopia_failure_is_retried_on_next_login(self):
        admin_sync.ensure_kopia_login()
        self.assertTrue(self.kopia_accepts("velha"))
        self.compose.return_value.returncode = 1
        warnings = admin_sync.sync_admin_password(USER, "nova")
        self.assertIn("Kopia não sincronizado", warnings[0])
        self.assertNotIn("nova", warnings[0])
        self.compose.return_value.returncode = 0
        self.compose.reset_mock()
        self.assertEqual(admin_sync.sync_admin_password(USER, "nova"), [])
        self.compose.assert_called_once()
        self.assertTrue(self.kopia_accepts("nova"))

    def test_komodo_down_has_readable_warning(self):
        self.komodo = mock.Mock(side_effect=httpx.ConnectError("[Errno -2] Name or service not known"))
        warnings = admin_sync.sync_admin_password(USER, "nova")
        self.assertEqual(len(warnings), 1)
        self.assertIn("não respondeu", warnings[0])
        self.assertTrue(self.kopia_accepts("nova"))

    def test_connected_repository_without_saved_password_is_not_recreated(self):
        admin_sync.ensure_kopia_login()
        self.exec_run.return_value.exit_code = 0
        warnings = admin_sync.sync_admin_password(USER, "nova")
        self.assertIn("GUIA_PRODUCAO", warnings[0])
        self.compose.assert_not_called()
        self.assertTrue(self.kopia_accepts("velha"))

    def test_password_over_72_bytes(self):
        long = "a" * 100
        self.assertEqual(admin_sync.sync_admin_password(USER, long), [])
        self.assertTrue(self.kopia_accepts(long))


class MainAdminTest(unittest.TestCase):
    def test_only_oldest_admin(self):
        users = {
            "comum": {"role": "user", "created_at": 1},
            "segundo": {"role": "admin", "created_at": 9},
            "dono": {"role": "admin", "created_at": 5},
        }
        with mock.patch.object(auth, "_read_store", return_value={"users": users}):
            self.assertEqual([u for u in users if auth.is_main_admin(u)], ["dono"])


if __name__ == "__main__":
    unittest.main()
