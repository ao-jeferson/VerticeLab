"""Layout do Início por conta: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import home_layout  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

authn = main.authn


class HomeLayout(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for obj, name, file in ((authn, "AUTH_FILE", "auth.json"), (authn, "SESSIONS_FILE", "s.json"), (home_layout, "FILE", "novo/l.json")):
            patcher = mock.patch.object(obj, name, root / file)
            patcher.start()
            self.addCleanup(patcher.stop)
        authn.ensure_auth_store()
        authn.create_first_admin("chefe", "Senha!Teste9")
        authn.create_user("ana", "Senha!Teste9", "user")
        self.ana = TestClient(main.app)
        self.ana.cookies.set(authn.SESSION_COOKIE, authn.create_session("ana"))
        self.bia = TestClient(main.app)
        self.bia.cookies.set(authn.SESSION_COOKIE, authn.create_session("chefe"))

    def test_comeca_vazio_e_guarda_por_conta(self):
        self.assertEqual(self.ana.get("/api/home-layout").json(), {"order": [], "groups": []})
        body = {"order": ["r:wiki"], "groups": [{"id": "casa0001", "name": "Casa", "keys": ["x:box"]}]}
        self.assertEqual(self.ana.put("/api/home-layout", json=body).status_code, 200)
        self.assertEqual(self.ana.get("/api/home-layout").json(), body)
        self.assertEqual(self.bia.get("/api/home-layout").json(), {"order": [], "groups": []})

    def test_app_nao_fica_em_dois_lugares(self):
        body = {"order": ["r:wiki"], "groups": [{"id": "casa0001", "name": "Casa", "keys": ["r:wiki"]}]}
        r = self.ana.put("/api/home-layout", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["order"], ["r:wiki"])
        self.assertEqual(r.json()["groups"][0]["keys"], [])

    def test_recusa_grupo_sem_nome_ou_com_id_ruim(self):
        r = self.ana.put("/api/home-layout", json={"groups": [{"id": "casa0001", "name": "  ", "keys": []}]})
        self.assertEqual(r.status_code, 400)
        r = self.ana.put("/api/home-layout", json={"groups": [{"id": "../x", "name": "Casa", "keys": []}]})
        self.assertEqual(r.status_code, 400)

    def test_grade_do_inicio_c23(self):
        body = {"order": [], "groups": [], "home": {"items": [
            {"kind": "app", "key": "r:wiki", "span": 1},
            {"kind": "widget", "key": "w1", "span": 2},
            {"kind": "group", "key": "casa0001", "span": 1},
            {"kind": "app", "key": "r:wiki", "span": 2},
        ]}}
        r = self.ana.put("/api/home-layout", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        salvo = self.ana.get("/api/home-layout").json()
        self.assertEqual([i["kind"] for i in salvo["home"]["items"]], ["app", "widget", "group"])
        self.assertEqual(salvo["home"]["items"][1]["span"], 2)
        # Cliente antigo sem home: continua sem home, sem erro.
        self.assertEqual(self.ana.put("/api/home-layout", json={"order": [], "groups": []}).status_code, 200)
        self.assertNotIn("home", self.ana.get("/api/home-layout").json())
        ruim = {"order": [], "groups": [], "home": {"items": [{"kind": "outro", "key": "x", "span": 1}]}}
        self.assertEqual(self.ana.put("/api/home-layout", json=ruim).status_code, 400)
        span_ruim = {"order": [], "groups": [], "home": {"items": [{"kind": "app", "key": "x", "span": 3}]}}
        self.assertEqual(self.ana.put("/api/home-layout", json=span_ruim).status_code, 400)

    def test_sem_sessao_nao_le(self):
        self.assertEqual(TestClient(main.app).get("/api/home-layout").status_code, 401)


if __name__ == "__main__":
    unittest.main()
