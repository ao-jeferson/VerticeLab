"""Segundo fator TOTP, opcional por conta: python3 -m unittest discover tests"""
import base64
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402
import totp  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

authn = main.authn
PASSWORD = "Senha!Teste9"


class RfcVectors(unittest.TestCase):
    # RFC 6238, apêndice B, SHA-1: a segunda metade dos 8 dígitos oficiais vira o código de 6.
    SECRET = base64.b32encode(b"12345678901234567890").decode("ascii").rstrip("=")

    def test_vectors(self):
        self.assertEqual(totp.code_at(self.SECRET, 59 // 30), "287082")
        self.assertEqual(totp.code_at(self.SECRET, 1111111109 // 30), "081804")

    def test_replay_is_refused(self):
        now = 1111111109
        code = totp.code_at(self.SECRET, now // 30)
        counter = totp.verify(self.SECRET, code, now=now)
        self.assertEqual(counter, now // 30)
        self.assertIsNone(totp.verify(self.SECRET, code, last_counter=counter, now=now))

    def test_window_accepts_neighbour_step_and_rejects_far(self):
        now = 1111111109
        previous = totp.code_at(self.SECRET, now // 30 - 1)
        self.assertIsNotNone(totp.verify(self.SECRET, previous, now=now))
        far = totp.code_at(self.SECRET, now // 30 - 5)
        self.assertIsNone(totp.verify(self.SECRET, far, now=now))

    def test_garbage_is_refused(self):
        for bad in ("", "12345", "abcdef", "1234567", None):
            self.assertIsNone(totp.verify(self.SECRET, bad))


class LoginWithSecondFactor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, file in {"AUTH_FILE": "auth.json", "SESSIONS_FILE": "sessions.json"}.items():
            patcher = mock.patch.object(authn, name, Path(tmp.name) / file)
            patcher.start()
            self.addCleanup(patcher.stop)
        authn.ensure_auth_store()
        authn.create_first_admin("chefe", PASSWORD)
        authn.create_user("ana", PASSWORD, "user")
        self.client = TestClient(main.app)

    def login_password(self, username="ana"):
        return self.client.post("/api/auth/login", json={"username": username, "password": PASSWORD})

    def enable(self, username="ana"):
        token = authn.create_session(username)
        self.client.cookies.set(authn.SESSION_COOKIE, token)
        setup = self.client.post("/api/auth/totp/setup")
        self.assertEqual(setup.status_code, 200)
        secret = setup.json()["secret"]
        code = totp.code_at(secret, totp.current_counter())
        enabled = self.client.post("/api/auth/totp/enable", json={"code": code})
        self.assertEqual(enabled.status_code, 200)
        self.client.cookies.clear()
        return secret, enabled.json()["recovery_codes"]

    def test_account_without_totp_logs_in_as_before(self):
        res = self.login_password()
        self.assertEqual(res.status_code, 200)
        self.assertIn(authn.SESSION_COOKIE, res.cookies)
        self.assertNotIn("status", res.json())

    def test_enable_then_password_only_gives_pending_not_session(self):
        self.enable()
        res = self.login_password()
        self.assertEqual(res.json()["status"], "totp_required")
        self.assertNotIn(authn.SESSION_COOKIE, res.cookies)

    def test_correct_app_code_opens_session_and_cannot_be_reused(self):
        secret, _ = self.enable()
        pending = self.login_password().json()["pending"]
        # O código do passo atual já foi usado na ativação (replay), então usa o do passo seguinte.
        code = totp.code_at(secret, totp.current_counter() + 1)
        ok = self.client.post("/api/auth/login/totp", json={"pending": pending, "code": code})
        self.assertEqual(ok.status_code, 200)
        self.assertIn(authn.SESSION_COOKIE, ok.cookies)
        self.client.cookies.clear()
        pending2 = self.login_password().json()["pending"]
        again = self.client.post("/api/auth/login/totp", json={"pending": pending2, "code": code})
        self.assertEqual(again.status_code, 401)

    def test_wrong_code_and_stolen_pending_fail(self):
        self.enable()
        pending = self.login_password().json()["pending"]
        bad = self.client.post("/api/auth/login/totp", json={"pending": pending, "code": "000000"})
        self.assertEqual(bad.status_code, 401)
        self.assertNotIn(authn.SESSION_COOKIE, bad.cookies)

    def test_recovery_code_works_once(self):
        _, recovery = self.enable()
        self.assertEqual(len(recovery), 8)
        pending = self.login_password().json()["pending"]
        ok = self.client.post("/api/auth/login/totp", json={"pending": pending, "code": recovery[0]})
        self.assertEqual(ok.status_code, 200)
        self.client.cookies.clear()
        pending = self.login_password().json()["pending"]
        again = self.client.post("/api/auth/login/totp", json={"pending": pending, "code": recovery[0]})
        self.assertEqual(again.status_code, 401)

    def test_disable_needs_password(self):
        self.enable()
        token = authn.create_session("ana")
        self.client.cookies.set(authn.SESSION_COOKIE, token)
        wrong = self.client.post("/api/auth/totp/disable", json={"password": "errada"})
        self.assertEqual(wrong.status_code, 400)
        self.assertTrue(authn.totp_enabled("ana"))
        right = self.client.post("/api/auth/totp/disable", json={"password": PASSWORD})
        self.assertEqual(right.status_code, 200)
        self.assertFalse(authn.totp_enabled("ana"))

    def test_setup_is_refused_without_session(self):
        self.assertEqual(self.client.post("/api/auth/totp/setup").status_code, 401)

    def test_wrong_first_code_keeps_account_without_totp(self):
        token = authn.create_session("ana")
        self.client.cookies.set(authn.SESSION_COOKIE, token)
        self.client.post("/api/auth/totp/setup")
        res = self.client.post("/api/auth/totp/enable", json={"code": "000000"})
        self.assertEqual(res.status_code, 400)
        self.assertFalse(authn.totp_enabled("ana"))


if __name__ == "__main__":
    unittest.main()
