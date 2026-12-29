"""QR code no Início: python3 -m unittest discover tests"""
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


class Qr(unittest.TestCase):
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

    def test_create_text(self):
        r = self.ana.post("/api/widgets", json={"kind": "qrcode", "target": "Wi-Fi da casa", "title": "Wi-Fi"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["text"], "Wi-Fi da casa")

    def test_empty_or_too_long_refused(self):
        self.assertEqual(self.ana.post("/api/widgets", json={"kind": "qrcode", "target": "   "}).status_code, 400)
        self.assertEqual(self.ana.post("/api/widgets", json={"kind": "qrcode", "target": "x" * 301}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
