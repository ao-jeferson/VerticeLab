"""Criação de endereço na Cloudflare, contra uma API simulada que guarda o que foi gravado."""
import base64
import json
import sys
import unittest
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import cloudflare  # noqa: E402
import cloudflare_api  # noqa: E402

TUNNEL = base64.b64encode(json.dumps({"a": "conta", "t": "tunel", "s": "x"}).encode()).decode()
HOST = "ollama.exemplo.com"
OTHER = {"hostname": "x.exemplo.com", "service": "http://x:1", "originRequest": {"noTLSVerify": True}}
END = {"service": "http_status:404"}


class Fake:
    def __init__(self, ingress=None, records=(), source="cloudflare"):
        self.config = {"ingress": ingress, "warp-routing": {"enabled": True}} if ingress else None
        self.records, self.source, self.writes, self.forbid = [dict(r) for r in records], source, [], False

    def __call__(self, request):
        path, ok = request.url.path.removeprefix("/client/v4"), lambda r: httpx.Response(200, json={"success": True, "result": r})
        if request.headers["authorization"] != "Bearer " + "t" * 40 or (self.forbid and request.method != "GET"):
            return httpx.Response(403, json={"success": False, "errors": [{"message": "Authentication error"}]})
        body = json.loads(request.content) if request.content else None
        if request.method != "GET":
            self.writes.append((request.method, path))
        if path == "/accounts/conta/cfd_tunnel/tunel/configurations":
            if body:
                self.config = body["config"]
            return ok({"config": self.config, "source": self.source})
        if path == "/zones":
            return ok([{"id": "z"}] if request.url.params["name"] == "exemplo.com" else [])
        if request.method == "GET":
            return ok([r for r in self.records if r["name"] == request.url.params.get("name")])
        self.records = [r for r in self.records if not path.endswith(r["id"])] + [{"id": "novo", **body}]
        return ok(body)


class CloudflareTest(unittest.TestCase):
    def client(self, fake):
        return httpx.Client(transport=httpx.MockTransport(fake), headers={"Authorization": "Bearer " + "t" * 40})

    def test_cria_rota_e_dns_sem_mexer_no_resto(self):
        fake = Fake([OTHER, {"hostname": "*.exemplo.com", "service": "http://y"}, END])
        with self.client(fake) as c:
            plan = cloudflare.plan(c, TUNNEL, HOST)
            self.assertEqual((len(plan["steps"]), plan["replaces"], fake.writes), (2, [], []))
            cloudflare.apply(c, TUNNEL, HOST, plan["code"])
            self.assertEqual([r.get("hostname") for r in fake.config["ingress"]], ["x.exemplo.com", HOST, "*.exemplo.com", None])
            self.assertEqual((fake.config["ingress"][0], fake.config["warp-routing"]), (OTHER, {"enabled": True}))
            self.assertEqual((fake.records[0]["content"], fake.records[0]["proxied"]), ("tunel.cfargotunnel.com", True))
            self.assertEqual(cloudflare.plan(c, TUNNEL, HOST)["steps"], [])

    def test_tunel_vazio_ganha_a_regra_final(self):
        fake = Fake()
        with self.client(fake) as c:
            cloudflare.apply(c, TUNNEL, HOST, cloudflare.plan(c, TUNNEL, HOST)["code"])
        self.assertEqual(fake.config["ingress"], [{"hostname": HOST, "service": cloudflare.SERVICE}, END])

    def test_dns_de_outro_servidor_aparece_antes_de_trocar(self):
        fake = Fake([END], [{"id": "r1", "type": "CNAME", "name": HOST, "content": "outro.cfargotunnel.com", "proxied": True}])
        with self.client(fake) as c:
            plan = cloudflare.plan(c, TUNNEL, HOST)
            self.assertIn("outro túnel", plan["replaces"][0])
            fake.records[0]["content"] = "192.0.2.1"
            with self.assertRaisesRegex(cloudflare.CloudflareError, "mudou"):
                cloudflare.apply(c, TUNNEL, HOST, plan["code"])
            self.assertEqual(fake.writes, [])
            cloudflare.apply(c, TUNNEL, HOST, cloudflare.plan(c, TUNNEL, HOST)["code"])
            self.assertEqual([r["content"] for r in fake.records], ["tunel.cfargotunnel.com"])

    def test_sem_permissao_ou_tunel_local(self):
        fake = Fake([END])
        with self.client(fake) as c:
            code = cloudflare.plan(c, TUNNEL, HOST)["code"]
            fake.forbid = True
            with self.assertRaisesRegex(cloudflare.CloudflareError, "DNS"):
                cloudflare.apply(c, TUNNEL, HOST, code)
        with self.client(Fake([END], source="local")) as c, self.assertRaisesRegex(cloudflare.CloudflareError, "arquivo local"):
            cloudflare.plan(c, TUNNEL, HOST)

    def test_rotas(self):
        cfg, fake = {"cloudflare_tunnel_token": TUNNEL, "exposure": "tunnel"}, Fake([END])
        app = FastAPI()
        app.include_router(cloudflare_api.router(lambda r: {"username": "dona"}, lambda: cfg, cfg.update, lambda: "exemplo.com", lambda *a: None))
        api = TestClient(app)
        real = lambda token: httpx.Client(transport=httpx.MockTransport(fake), headers={"Authorization": f"Bearer {token}"})  # noqa: E731
        with mock.patch.object(cloudflare, "connect", real):
            self.assertEqual(api.get("/api/cloudflare/address", params={"host": HOST}).status_code, 409)
            self.assertEqual(api.post("/api/cloudflare/token", json={"token": "e" * 40}).status_code, 400)
            self.assertEqual(api.post("/api/cloudflare/token", json={"token": "t" * 40}).json(), {"token": True})
            self.assertNotIn("t" * 40, api.get("/api/cloudflare").text)
            for host in ("ollama.outro.com", "exemplo.com", "a/../b.exemplo.com"):
                self.assertEqual(api.get("/api/cloudflare/address", params={"host": host}).status_code, 400)
            plan = api.get("/api/cloudflare/address", params={"host": HOST}).json()
            self.assertEqual(api.post("/api/cloudflare/address", json={"host": HOST, "code": "errado"}).status_code, 502)
            self.assertEqual(api.post("/api/cloudflare/address", json={"host": HOST, "code": plan["code"]}).status_code, 200)
        self.assertEqual(len(fake.records), 1)

    def test_automatico_cria_sem_trocar_e_pede_confirmacao_quando_troca(self):
        cfg = {"cloudflare_tunnel_token": TUNNEL, "exposure": "tunnel", "cloudflare_api_token": "t" * 40}
        app = FastAPI()
        app.include_router(cloudflare_api.router(lambda r: {"username": "dona"}, lambda: cfg, cfg.update, lambda: "exemplo.com", lambda *a: None))
        api = TestClient(app)
        # Caso 1: endereço novo, nada a trocar: cria sozinho.
        fake = Fake([END])
        real = lambda token: httpx.Client(transport=httpx.MockTransport(fake), headers={"Authorization": f"Bearer {token}"})  # noqa: E731
        with mock.patch.object(cloudflare, "connect", real):
            done = api.post("/api/cloudflare/address/auto", json={"host": HOST}).json()
            self.assertEqual(done["status"], "created")
            self.assertEqual(len(fake.records), 1)
            # Segunda vez: já está certo, nada a fazer.
            self.assertEqual(api.post("/api/cloudflare/address/auto", json={"host": HOST}).json()["status"], "ok")
        # Caso 2: o DNS aponta para outro túnel: não grava, pede confirmação.
        other = [{"id": "r1", "type": "CNAME", "name": HOST, "content": "outro.cfargotunnel.com", "proxied": True}]
        fake = Fake([END], other)
        real = lambda token: httpx.Client(transport=httpx.MockTransport(fake), headers={"Authorization": f"Bearer {token}"})  # noqa: E731
        with mock.patch.object(cloudflare, "connect", real):
            done = api.post("/api/cloudflare/address/auto", json={"host": HOST}).json()
            self.assertEqual(done["status"], "confirm")
            self.assertIn("outro túnel", done["replaces"][0])
            self.assertEqual(fake.writes, [])
        # Caso 3: sem token da API, o automático recusa (a tela mostra o formulário).
        cfg.pop("cloudflare_api_token")
        self.assertEqual(api.post("/api/cloudflare/address/auto", json={"host": HOST}).status_code, 409)


if __name__ == "__main__":
    unittest.main()
