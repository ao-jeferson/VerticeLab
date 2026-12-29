"""Altura e rolagem dos widgets no Início: python3 -m unittest discover tests"""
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


class Height(unittest.TestCase):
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
        authn.create_user("bia", "Senha!Teste9", "user")
        self.ana = TestClient(main.app)
        self.ana.cookies.set(authn.SESSION_COOKIE, authn.create_session("ana"))
        self.bia = TestClient(main.app)
        self.bia.cookies.set(authn.SESSION_COOKIE, authn.create_session("bia"))
        self.wid = self.ana.post("/api/widgets", json={"kind": "notes"}).json()["id"]

    def test_set_alto_and_back(self):
        r = self.ana.put(f"/api/widgets/{self.wid}/height", json={"height": "alto"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(home_widgets.get("ana", self.wid)["height"], "alto")
        self.assertEqual(self.ana.put(f"/api/widgets/{self.wid}/height", json={"height": "normal"}).status_code, 200)

    def test_invalid_height_refused(self):
        self.assertEqual(self.ana.put(f"/api/widgets/{self.wid}/height", json={"height": "gigante"}).status_code, 422)

    def test_other_user_cannot_change_it(self):
        self.assertEqual(self.bia.put(f"/api/widgets/{self.wid}/height", json={"height": "alto"}).status_code, 404)


if __name__ == "__main__":
    unittest.main()
