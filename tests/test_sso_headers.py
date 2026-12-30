"""Login pelo Authelia: cabeçalhos de identidade só valem com o segredo do Traefik, domínio e ligado.
Cada caso de falsificação precisa cair em None."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import auth

SECRET = "segredo-do-traefik-123"
GOOD = {"remote-user": "jeferson", "x-verticelab-proxy": SECRET}


def call(headers, **overrides):
    options = {"enabled": True, "has_domain": True, "secret": SECRET}
    options.update(overrides)
    with mock.patch.object(auth, "get_user", side_effect=lambda name: {"username": name} if name == "jeferson" else None):
        return auth.sso_user(headers, **options)


class SsoHeadersTest(unittest.TestCase):
    def test_valid_request_from_proxy_returns_existing_user(self):
        self.assertEqual(call(GOOD), "jeferson")

    def test_off_by_default_ignores_everything(self):
        self.assertIsNone(call(GOOD, enabled=False))

    def test_direct_ip_without_domain_is_ignored(self):
        self.assertIsNone(call(GOOD, has_domain=False))

    def test_without_configured_secret_nothing_is_trusted(self):
        self.assertIsNone(call(GOOD, secret=""))

    def test_missing_proxy_secret_is_forgery(self):
        self.assertIsNone(call({"remote-user": "jeferson"}))

    def test_wrong_proxy_secret_is_forgery(self):
        self.assertIsNone(call({"remote-user": "jeferson", "x-verticelab-proxy": "chute"}))

    def test_secret_prefix_is_not_enough(self):
        self.assertIsNone(call({"remote-user": "jeferson", "x-verticelab-proxy": SECRET[:5]}))

    def test_unknown_account_is_not_created_from_header(self):
        self.assertIsNone(call({"remote-user": "intruso", "x-verticelab-proxy": SECRET}))

    def test_empty_user_is_ignored(self):
        self.assertIsNone(call({"remote-user": "  ", "x-verticelab-proxy": SECRET}))


if __name__ == "__main__":
    unittest.main()
