"""Permissões da API com sessões reais: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import access  # noqa: E402
import main  # noqa: E402
from fastapi.routing import APIRoute  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

authn = main.authn
PASSWORD = "Senha!Teste9"
STORES = {"AUTH_FILE": "auth.json", "SESSIONS_FILE": "sessions.json"}


def api_routes():
    for route in main.app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/api/"):
            for method in route.methods:
                yield method, route.path.replace("{direction}", "back").replace("{", "").replace("}", ""), route.path


class AccessTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, file in STORES.items():
            patcher = mock.patch.object(authn, name, Path(tmp.name) / file)
            patcher.start()
            self.addCleanup(patcher.stop)
        authn.ensure_auth_store()
        authn.create_first_admin("chefe", PASSWORD)
        authn.create_user("ana", PASSWORD, "user")
        self.ana = self.client("ana")

    def client(self, user):
        client = TestClient(main.app)
        client.cookies.set(authn.SESSION_COOKIE, authn.create_session(user))
        return client

    def test_usuario_comum_so_chama_o_que_esta_na_lista(self):
        refused = 0
        for method, path, template in api_routes():
            if path in access.PUBLIC_PATHS or access.user_allowed(method, path):
                continue
            with self.subTest(rota=f"{method} {template}"):
                r = self.ana.request(method, path, json={})
                self.assertEqual((r.status_code, r.json()), (403, {"detail": "Só administradores podem fazer isto."}))
                refused += 1
        self.assertGreater(refused, 50)

    def test_nenhuma_escrita_alem_da_propria_conta(self):
        writes = {(m, t) for m, p, t in api_routes() if m != "GET" and access.user_allowed(m, p)}
        self.assertEqual(writes, {
            ("POST", "/api/auth/password"), ("POST", "/api/auth/language"), ("POST", "/api/wallpapers"),
            ("DELETE", "/api/wallpapers/{key}"), ("POST", "/api/notifications/push/subscribe"),
            ("POST", "/api/widgets"), ("POST", "/api/auth/totp/setup"), ("POST", "/api/auth/totp/enable"),
            ("POST", "/api/auth/totp/disable"), ("PUT", "/api/widgets/order"), ("PUT", "/api/widgets/{widget_id}/place"),
            ("PUT", "/api/widgets/{widget_id}/note"), ("PUT", "/api/widgets/{widget_id}/span"),
            ("PUT", "/api/widgets/{widget_id}/tasks"),
            ("DELETE", "/api/widgets/{widget_id}"),
            ("PUT", "/api/home-layout"),
        })

    def test_lista_so_tem_rotas_que_existem(self):
        paths = [(m, p) for m, p, _ in api_routes()]
        for method, rules in access.USER_ROUTES.items():
            for rule in rules:
                self.assertTrue(any(m == method and access._ALLOWED[method].fullmatch(p) and p.count("/") == rule.count("/")
                                    for m, p in paths), rule)

    def test_sem_sessao_nada_abre_nem_com_host_adulterado(self):
        for host in ("painel.local", "x/y?", "x/api/health?", "x/api/health#"):
            for method, path, template in api_routes():
                if path in access.PUBLIC_PATHS:
                    continue
                with self.subTest(host=host, rota=f"{method} {template}"):
                    r = TestClient(main.app).request(method, path, json={}, headers={"Host": host})
                    self.assertEqual(r.status_code, 401)

    def test_host_adulterado_nao_da_poder_a_usuario_comum(self):
        r = self.ana.get("/api/admin/config", headers={"Host": "x/api/system?"})
        self.assertEqual(r.status_code, 403)

    def test_administrador_passa(self):
        self.assertEqual(self.client("chefe").get("/api/users").status_code, 200)
        self.assertEqual(self.ana.get("/api/wallpapers").status_code, 200)

    def test_token_nao_segue_para_outro_servidor(self):
        chefe = self.client("chefe")
        body = {"domain": "", "git_repo_url": "https://outro.example/r.git", "dns_type": "", "dns_api_url": "", "webhook_url": ""}
        with mock.patch.multiple(main, GITHUB_TOKEN="segredo", GIT_REPO_URL="https://github.com/a/b"):
            for url in ("https://outro.example/r.git", "ext::sh -c id", "https://github.com@outro.example/r"):
                r = chefe.post("/api/admin/config", json={**body, "git_repo_url": url})
                self.assertEqual(r.status_code, 400, url)
            self.assertEqual(main.GIT_REPO_URL, "https://github.com/a/b")
        saved = {"github_token": "segredo", "repo_url": "https://github.com/a/b"}
        with mock.patch.object(main.setupdb, "get_config", return_value=saved), mock.patch.object(main.setupdb, "set_config") as write:
            r = chefe.post("/api/setup/config", json={"repo_url": "https://outro.example/r.git"})
        self.assertEqual(r.status_code, 400)
        write.assert_not_called()


class ParidadeComORust(unittest.TestCase):
    """O Rust lê o mesmo tests/fixtures/access_cases.json e tem que dar a mesma decisão."""

    def test_decisoes_batem_com_o_fixture(self):
        import json
        raw = json.loads((Path(__file__).resolve().parent / "fixtures" / "access_cases.json").read_text(encoding="utf-8"))
        for c in raw["cases"]:
            with self.subTest(method=c["method"], path=c["path"]):
                self.assertEqual(access.user_allowed(c["method"], c["path"]), c["user_allowed"])

    def test_fonte_unica_de_regras(self):
        import json
        rules = json.loads((Path(__file__).resolve().parent.parent / "app" / "access_rules.json").read_text(encoding="utf-8"))
        self.assertEqual(access.PUBLIC_PATHS, set(rules["public_paths"]))
        self.assertEqual(access.PASSWORD_CHANGE_PATHS, set(rules["password_change_paths"]))


if __name__ == "__main__":
    unittest.main()
