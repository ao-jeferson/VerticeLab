"""O atualizador do painel com o SSO: desligado não importa nada; ligado e sem import segue sem a rota."""

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

import panel_updater  # noqa: E402


class SsoOverlaysTest(unittest.TestCase):
    def test_off_never_imports_infra_apply(self):
        with mock.patch.dict(sys.modules, {"infra_apply": None}), \
                mock.patch.object(panel_updater, "print", create=True), \
                mock.patch("admin_sync.read_setting", return_value="0"):
            self.assertEqual(panel_updater._sso_overlays(), [])

    def test_on_but_import_fails_continues_without_route(self):
        err = []
        with mock.patch.dict(sys.modules, {"infra_apply": None}), \
                mock.patch("admin_sync.read_setting", return_value="1"), \
                mock.patch("builtins.print", side_effect=lambda *a, **k: err.append(a)):
            self.assertEqual(panel_updater._sso_overlays(), [])
        self.assertTrue(any("segue sem a rota" in str(a) for a in err))

    def test_on_and_ok_returns_overlay(self):
        fake = mock.Mock()
        fake.sso_overlay.return_value = ["docker-compose.sso.yml"]
        fake._authelia_on.return_value = True
        with mock.patch.dict(sys.modules, {"infra_apply": fake}), \
                mock.patch("admin_sync.read_setting", side_effect=lambda k: {"VERTICELAB_SSO": "1", "DOMAIN": "casa.exemplo.com", "VERTICELAB_PROXY_SECRET": "s"}.get(k, "")):
            self.assertEqual(panel_updater._sso_overlays(), ["docker-compose.sso.yml"])


class StandaloneRunTest(unittest.TestCase):
    def test_container_style_run_loads_without_sso_modules(self):
        # O container auxiliar executa o arquivo sozinho: precisa carregar mesmo sem os módulos do painel.
        result = subprocess.run([sys.executable, str(APP / "panel_updater.py")], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("uso:", result.stderr)


if __name__ == "__main__":
    unittest.main()
