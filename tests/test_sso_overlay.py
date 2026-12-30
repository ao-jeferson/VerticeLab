"""A rota do painel pelo domínio só entra com SSO, domínio real, Authelia na cadeia e segredo.
Com a opção desligada, o compose tem de sair igual ao de antes."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import infra_apply

ON = dict(domain="casa.exemplo.com", sso_on=True, authelia_on=True, secret="s3gredo")


class SsoOverlayTest(unittest.TestCase):
    def test_only_when_everything_is_on(self):
        self.assertEqual(infra_apply.sso_overlay(**ON), [infra_apply.SSO_OVERLAY])

    def test_off_by_default_changes_nothing(self):
        self.assertEqual(infra_apply.sso_overlay(**{**ON, "sso_on": False}), [])

    def test_no_route_without_authelia_in_the_chain(self):
        self.assertEqual(infra_apply.sso_overlay(**{**ON, "authelia_on": False}), [])
        self.assertEqual(infra_apply.sso_overlay(**{**ON, "authelia_on": None}), [])

    def test_no_route_without_real_domain(self):
        self.assertEqual(infra_apply.sso_overlay(**{**ON, "domain": ""}), [])
        self.assertEqual(infra_apply.sso_overlay(**{**ON, "domain": "seudominio.com"}), [])

    def test_no_route_without_secret(self):
        self.assertEqual(infra_apply.sso_overlay(**{**ON, "secret": ""}), [])

    def test_ip_mode_is_the_same_with_flag_on(self):
        with mock.patch.object(infra_apply.admin_sync, "read_setting", return_value=""):
            self.assertEqual(infra_apply.compose_overlays(), ["docker-compose.local.yml"])

    def test_secret_is_generated_once_and_not_rewritten(self):
        first = infra_apply.proxy_secret_env({})
        self.assertTrue(first["VERTICELAB_PROXY_SECRET"])
        self.assertEqual(infra_apply.proxy_secret_env({"VERTICELAB_PROXY_SECRET": "x"}), {})

    def test_overlay_file_keeps_the_chain_order(self):
        text = (Path(__file__).resolve().parents[1] / "infra" / "docker-compose.sso.yml").read_text(encoding="utf-8")
        self.assertIn("middlewares=vl-proxy@docker,authelia@docker", text)
        self.assertIn('Remote-User="', text)


if __name__ == "__main__":
    unittest.main()
