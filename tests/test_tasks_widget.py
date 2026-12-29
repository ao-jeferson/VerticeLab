"""Lista de tarefas no Início: python3 -m unittest discover tests"""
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


class Tasks(unittest.TestCase):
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
        self.wid = self.ana.post("/api/widgets", json={"kind": "tasks"}).json()["id"]

    def test_save_and_trim_empty(self):
        items = [{"id": "a1", "text": "  Pagar   conta ", "done": False}, {"id": "a2", "text": "   ", "done": True}]
        r = self.ana.put(f"/api/widgets/{self.wid}/tasks", json={"items": items})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(home_widgets.get("ana", self.wid)["items"], [{"id": "a1", "text": "Pagar conta", "done": False}])

    def test_other_user_cannot_touch_list(self):
        r = self.bia.put(f"/api/widgets/{self.wid}/tasks", json={"items": []})
        self.assertEqual(r.status_code, 404)

    def test_too_many_tasks_refused(self):
        items = [{"id": str(i), "text": "x", "done": False} for i in range(home_widgets.MAX_TASKS + 1)]
        r = self.ana.put(f"/api/widgets/{self.wid}/tasks", json={"items": items})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
