"""Imagem no Início: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import auth as authn  # noqa: E402
import home_widgets  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


class Image(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for obj, name, file in ((authn, "AUTH_FILE", "auth.json"), (authn, "SESSIONS_FILE", "s.json"), (home_widgets, "FILE", "novo/w.json")):
            patcher = mock.patch.object(obj, name, root / file)
            patcher.start()
            self.addCleanup(patcher.stop)
        authn.ensure_auth_store()
        authn.create_first_admin("chefe", "Senha!Teste9")
        authn.create_user("ana", "Senha!Teste9", "user")
        self.ana = TestClient(main.app)
        self.ana.cookies.set(authn.SESSION_COOKIE, authn.create_session("ana"))

    def test_https_image_saved(self):
        r = self.ana.post("/api/widgets", json={"kind": "image", "target": "https://exemplo.com/foto.jpg", "title": "Praia"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["url"], "https://exemplo.com/foto.jpg")

    def test_data_or_script_refused(self):
        for bad in ("data:image/svg+xml,<svg onload=alert(1)>", "javascript:alert(1)"):
            self.assertEqual(self.ana.post("/api/widgets", json={"kind": "image", "target": bad}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
