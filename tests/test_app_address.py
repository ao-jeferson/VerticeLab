"""Endereço do app no domínio: chega a este servidor, a outro, ou a nenhum."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_address  # noqa: E402
import main  # noqa: E402

HOST = "ollama.exemplo.com"
ROUTE = {"rule": f"Host(`{HOST}`)", "status": "enabled", "name": "ollama@docker"}
COMPOSE = f"services:\n  ollama:\n    image: x\n    labels:\n      - \"traefik.http.routers.ollama.rule=Host(`{HOST}`)\"\n"


class AddressTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        app = Path(tmp.name) / main.APPS_DIR / "ollama"
        app.mkdir(parents=True)
        (app / "docker-compose.yml").write_text(COMPOSE)
        main._invalidate(f"address:ollama:{HOST}")
        for patcher in (
            mock.patch.object(main, "REPO_DIR", Path(tmp.name)),
            mock.patch.object(main, "DOMAIN", "exemplo.com"),
            mock.patch.object(main, "_require_admin"),
            mock.patch.object(main, "_db", return_value={"exposure": "tunnel"}),
            mock.patch.object(main, "_container_problem", return_value="O app ainda está iniciando."),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def check(self, public, home=200, routers=(ROUTE,)):
        def answer(request):
            if request.url.path == "/api/http/routers":
                return httpx.Response(200, json=list(routers))
            self.assertEqual(request.url.host, HOST)
            if request.url.path == app_address.CHECK_PATH:
                if isinstance(public, Exception):
                    raise public
                return public
            return httpx.Response(home)
        real = httpx.AsyncClient
        with mock.patch.object(main.httpx, "AsyncClient", lambda **kw: real(transport=httpx.MockTransport(answer), **kw)):
            return asyncio.run(main.app_public_address("ollama", None))

    def test_404_de_outro_servidor_nao_passa_por_instalado(self):
        # Caso real: o Traefik de outro servidor atende o domínio e não conhece o app.
        r = self.check(httpx.Response(404, text="404 page not found"))
        self.assertEqual(r["state"], "wrong")
        self.assertIn("outro servidor", r["message"])
        self.assertIn("http://verticelab-traefik:80", r["message"])

    def test_outro_painel_no_mesmo_dominio(self):
        self.assertIn("outro servidor", self.check(httpx.Response(200, json={"boot_id": "outro"}))["message"])
        main._invalidate(f"address:ollama:{HOST}")
        self.assertIn("outro servidor", self.check(httpx.Response(200, text="<html>"))["message"])

    def test_chega_aqui(self):
        here = httpx.Response(200, json={"boot_id": main.BOOT_ID})
        self.assertEqual(self.check(here)["state"], "ok")
        main._invalidate(f"address:ollama:{HOST}")
        # Um app pode responder 404 na raiz: com a rota certa, não é problema do endereço.
        self.assertEqual(self.check(here, home=404)["state"], "ok")
        main._invalidate(f"address:ollama:{HOST}")
        self.assertIn("não responde", self.check(here, home=502)["message"])

    def test_sem_dns_ou_tunel(self):
        for public in (httpx.ConnectError("sem DNS"), httpx.Response(530)):
            main._invalidate(f"address:ollama:{HOST}")
            self.assertIn("não abre pela internet", self.check(public)["message"])

    def test_login_ou_desafio_da_cloudflare_nao_e_erro(self):
        for public in (httpx.Response(302, headers={"location": "https://x.cloudflareaccess.com/login"}),
                       httpx.Response(403), httpx.ReadTimeout("lento")):
            main._invalidate(f"address:ollama:{HOST}")
            self.assertEqual(self.check(public)["state"], "unknown")

    def test_rota_ausente_ou_recusada_diz_o_motivo(self):
        r = self.check(httpx.Response(404), routers=())
        self.assertEqual(r["message"], "O Traefik ainda não tem a rota deste app. O app ainda está iniciando.")
        main._invalidate(f"address:ollama:{HOST}")
        bad = {**ROUTE, "status": "disabled", "error": ["middleware \"authelia@docker\" does not exist"]}
        self.assertIn("authelia@docker", self.check(httpx.Response(404), routers=(bad,))["message"])

    def test_sem_dominio_nao_testa(self):
        with mock.patch.object(main, "DOMAIN", ""):
            self.assertEqual(asyncio.run(main.app_public_address("ollama", None))["state"], "none")

    def test_prova_abre_sem_login_e_so_traz_o_identificador(self):
        r = TestClient(main.app).get(app_address.CHECK_PATH)
        self.assertEqual((r.status_code, r.json()), (200, {"boot_id": main.BOOT_ID}))

    def test_motivos_do_container(self):
        ok = {"State": {"Status": "running"}, "NetworkSettings": {"Networks": {"proxy": {}}}}
        self.assertEqual(app_address.container_problem(ok), "")
        self.assertIn("proxy", app_address.container_problem({**ok, "NetworkSettings": {"Networks": {"outra": {}}}}))
        self.assertIn("não está no ar", app_address.container_problem({"State": {"Status": "exited"}}))
        self.assertIn("acusa falha", app_address.container_problem({"State": {"Status": "running", "Health": {"Status": "unhealthy"}}}))


if __name__ == "__main__":
    unittest.main()
