"""PWA instalável: Cache-Control do shell/SW/manifest e assets com hash."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


class PwaCacheTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dist = Path(tmp.name)
        (dist / "index.html").write_text("<html>painel</html>")
        (dist / "sw.js").write_text("// sw")
        (dist / "manifest.webmanifest").write_text("{}")
        (dist / "assets").mkdir()
        (dist / "assets" / "index-abc123.js").write_text("// app")
        patcher = mock.patch.object(main, "FRONTEND_DIST", dist)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TestClient(main.app)

    def test_shell_sw_e_manifest_sem_cache_preso(self):
        for path in ("/", "/sw.js", "/manifest.webmanifest", "/alguma-tela"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200, path)
            self.assertEqual(r.headers.get("cache-control"), "no-cache", path)

    def test_asset_com_hash_cacheia_para_sempre(self):
        r = self.client.get("/assets/index-abc123.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("immutable", r.headers.get("cache-control", ""))


if __name__ == "__main__":
    unittest.main()
