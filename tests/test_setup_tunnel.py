"""Assistente: túnel da Cloudflare, correção de etapas e endereço no domínio."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import infra_apply  # noqa: E402
import main  # noqa: E402
import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

authn = main.authn
UNAUTHORIZED = 'ERR Unable to establish connection. error="Unauthorized: Tunnel not found" connIndex=0'
NO_DNS = 'ERR edge discovery: error looking up Cloudflare edge IPs: the DNS query failed error="no such host"'


class TunnelStateTest(unittest.TestCase):
    def state(self, logs="", connections=0, status="running"):
        container = SimpleNamespace(status=status, logs=lambda tail: logs.encode())
        client = SimpleNamespace(containers=SimpleNamespace(get=lambda name: container))
        with mock.patch.object(infra_apply.docker, "from_env", return_value=client), \
                mock.patch.object(infra_apply, "_tunnel_connections", return_value=connections):
            return infra_apply.tunnel_state()

    def test_motivo_vem_da_mensagem_mais_recente(self):
        self.assertEqual(self.state("INF Starting tunnel"), "connecting")
        self.assertEqual(self.state(UNAUTHORIZED), "rejected")
        self.assertEqual(self.state(NO_DNS, status="restarting"), "network")
        self.assertEqual(self.state(f"{UNAUTHORIZED}\n{NO_DNS}"), "network")
        self.assertEqual(self.state(UNAUTHORIZED, connections=2), "connected")


class SetupTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg, self.env = {}, {}
        compose = SimpleNamespace(returncode=0, stdout="", stderr="")
        for patcher in (
            mock.patch.object(authn, "AUTH_FILE", Path(tmp.name) / "auth.json"),
            mock.patch.object(authn, "SESSIONS_FILE", Path(tmp.name) / "sessions.json"),
            mock.patch.object(main.setupdb, "ensure_schema"),
            mock.patch.object(main.setupdb, "get_config", side_effect=lambda: dict(self.cfg)),
            mock.patch.object(main.setupdb, "set_config", side_effect=self.cfg.update),
            mock.patch.object(main.admin_sync, "read_setting", side_effect=lambda key: self.env.get(key, "")),
            mock.patch.object(main.admin_sync, "write_setting", side_effect=self.env.__setitem__),
            mock.patch.object(main, "_sync_panels"),
            mock.patch.object(infra_apply, "infra_dir"),
            mock.patch.object(infra_apply, "tunnel_state", return_value="connecting"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        for name, value in (("run_compose", compose), ("remove_container", None)):
            patcher = mock.patch.object(infra_apply, name, return_value=value)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        authn.ensure_auth_store()
        self.client = TestClient(main.app)
        self.assertEqual(self.client.post("/api/setup/account", json={"username": "chefe", "password": "primeira"}).status_code, 200)

    def test_liga_so_o_tunel_com_o_token_salvo_e_nao_o_devolve(self):
        self.assertEqual(self.client.post("/api/setup/tunnel").status_code, 400)
        self.cfg.update(domain="a.com", exposure="tunnel", cloudflare_tunnel_token="segredo")
        r = self.client.post("/api/setup/tunnel")
        self.assertEqual((r.status_code, r.json()), (200, {"state": "connecting"}))
        self.assertEqual(self.env["CLOUDFLARE_TUNNEL_TOKEN"], "segredo")
        self.assertEqual(self.run_compose.call_args.args[-1], "cloudflared")
        self.assertIn("--no-deps", self.run_compose.call_args.args)

    def test_falha_do_compose_nao_mostra_o_token(self):
        self.cfg.update(domain="a.com", exposure="tunnel", cloudflare_tunnel_token="segredo")
        self.run_compose.return_value = SimpleNamespace(returncode=1, stdout="", stderr="falhou segredo")
        r = self.client.post("/api/setup/tunnel")
        self.assertEqual(r.status_code, 500)
        self.assertNotIn("segredo", r.text)
        self.assertFalse(main._setup_lock.locked())

    def test_trocar_para_acesso_sem_tunel_desliga_o_conector(self):
        self.env["CLOUDFLARE_TUNNEL_TOKEN"] = "segredo"
        self.assertEqual(self.client.post("/api/setup/domain", json={"domain": ""}).status_code, 200)
        self.remove_container.assert_called_once_with(infra_apply.CLOUDFLARED_CONTAINER)
        self.assertEqual(self.env["CLOUDFLARE_TUNNEL_TOKEN"], "")

    def test_depois_de_instalado_o_assistente_nao_mexe_no_tunel(self):
        self.env[main.admin_sync.INSTALLED_AT_KEY] = "2026"
        self.assertEqual(self.client.post("/api/setup/tunnel").status_code, 409)
        self.client.post("/api/setup/domain", json={"domain": ""})
        self.remove_container.assert_not_called()

    def test_corrige_o_administrador_com_a_senha_atual(self):
        change = {"username": "dona", "password": "segunda", "current": "errada"}
        self.assertEqual(self.client.post("/api/setup/account", json=change).status_code, 400)
        self.assertEqual(TestClient(main.app).post("/api/setup/account", json={**change, "current": "primeira"}).status_code, 409)
        self.assertEqual(self.client.post("/api/setup/account", json={**change, "current": "primeira"}).status_code, 200)
        self.assertEqual([u["username"] for u in authn.list_users()], ["dona"])
        self.assertTrue(authn.check_credentials("dona", "segunda"))
        self.assertTrue(authn.is_main_admin("dona"))
        self.assertEqual(self.client.get("/api/setup/tunnel").status_code, 200)
        self.env[main.admin_sync.INSTALLED_AT_KEY] = "2026"
        self.assertEqual(self.client.post("/api/setup/account", json={**change, "current": "segunda"}).status_code, 409)

    def test_outro_servidor_git_descarta_o_token_antigo(self):
        self.cfg.update(repo_url="https://github.com/a/b", github_token="segredo")
        r = self.client.post("/api/setup/config", json={"repo_url": "https://gitlab.com/a/b", "forget_token": True})
        self.assertEqual((r.status_code, r.json()["steps"]["github_token"]), (200, False))
        self.assertEqual(self.cfg["github_token"], "")

    def test_conclusao_sem_rede_avisa_e_token_recusado_para(self):
        cfg = {"domain": "a.com", "exposure": "tunnel", "cloudflare_tunnel_token": "segredo"}
        with mock.patch.object(infra_apply, "write_env"), mock.patch.object(infra_apply, "wait_services", return_value=[]) as wait, \
                mock.patch.object(infra_apply, "wait_tunnel", return_value="network") as tunnel:
            self.assertIn("7844", main._setup_deps(cfg)[0])
            self.assertNotIn("cloudflared", wait.call_args.args[0])
            tunnel.return_value = "connected"
            self.assertEqual(main._setup_deps(cfg), [])
            self.assertIn("cloudflared", wait.call_args.args[0])
            tunnel.return_value = "rejected"
            with self.assertRaises(main.HTTPException):
                main._setup_deps(cfg)

    def test_dominio_so_vale_se_chegar_a_este_painel(self):
        def opens(response):
            real = httpx.AsyncClient
            with mock.patch.object(main.httpx, "AsyncClient",
                                   lambda **kw: real(transport=httpx.MockTransport(lambda request: response), **kw)):
                return asyncio.run(main._panel_opens("https://vertice.a.com"))
        self.assertTrue(opens(httpx.Response(200, json={"boot_id": main.BOOT_ID})))
        self.assertTrue(opens(httpx.Response(302, headers={"location": "https://x.cloudflareaccess.com/login"})))
        self.assertFalse(opens(httpx.Response(302, headers={"location": "https://outro.com/"})))
        self.assertFalse(opens(httpx.Response(200, json={"boot_id": "outro"})))
        self.assertFalse(opens(httpx.Response(530, text="erro")))
        self.assertFalse(opens(httpx.Response(200, json=[])))

    def test_endereco_publico_vazio_sem_dominio(self):
        with mock.patch.object(main, "DOMAIN", ""):
            self.assertEqual(TestClient(main.app).get("/api/setup/public-address").json(), {"url": "", "open": False})


if __name__ == "__main__":
    unittest.main()
