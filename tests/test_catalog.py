"""Catálogo consumido do verticelab-catalogo: python3 -m unittest discover tests"""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import catalog  # noqa: E402


def content(*apps, schema=1):
    """Cada app parte de um que a Loja aceita."""
    ready = [{"image": "a/x:1", "port": 80, "compose": f"apps/{a['id']}/docker-compose.yml", **a} for a in apps]
    return json.dumps({"schema": schema, "apps": ready}).encode()


def one(**fields):
    return catalog.parse(content({"id": "x", **fields})).get("x")


class Parse(unittest.TestCase):
    def test_socket_do_docker_vem_nos_defaults_so_quando_marcado(self):
        self.assertTrue(catalog._defaults({"docker_socket": True})["docker_socket"])
        self.assertNotIn("docker_socket", catalog._defaults({"docker_socket": False}))
        self.assertNotIn("docker_socket", catalog._defaults({}))

    def test_copia_que_vem_com_o_painel(self):
        apps = catalog.parse(catalog.BUNDLED.read_bytes())
        total = sum("compose" in a for a in json.loads(catalog.BUNDLED.read_bytes())["apps"])
        self.assertEqual(len(apps), total)
        self.assertGreater(sum("image" in a for a in apps.values()), 600)
        self.assertEqual(apps["vikunja"]["user"], "1000:0")
        self.assertEqual(apps["ntfy"]["defaults"], {"command": "serve"})

    def test_formato_desconhecido_e_recusado(self):
        for bad in (b"[]", b"{", content({"id": "x"}, schema=2), content()):
            with self.assertRaises(ValueError):
                catalog.parse(bad)

    def test_dado_perigoso_nao_entra(self):
        self.assertEqual(catalog.parse(content({"id": "x", "image": "a/x:1", "volumes": ["/proc/x"]}, {"id": "ok"})).keys(), {"ok"})
        self.assertNotIn("user", one(image="a/x:1", user="0; rm -rf /"))
        self.assertEqual(one(defaults={"env": [{"name": "A B"}, {"name": "OK"}]})["defaults"], {"env": [{"name": "OK"}]})
        self.assertEqual(catalog.parse(content({"id": "../x"}, {"id": "ok"})).keys(), {"ok"})

    def test_app_sem_imagem_porta_ou_compose_fica_fora_da_loja(self):
        for bad in ({"image": ""}, {"image": "a/x:1\n    privileged: true"}, {"port": "80\n"}, {"port": None}, {"compose": None}):
            raw = content({"id": "x", **bad}, {"id": "ok"})
            self.assertEqual(catalog.parse(raw).keys(), {"ok"}, bad)
            self.assertEqual(catalog.icon_ids(raw), {"x", "ok"})

    def test_icone_do_repositorio_ou_do_selfhst(self):
        self.assertEqual(one(icon="apps/x/icon.png")["icon"], f"{catalog.FILES_URL}/apps/x/icon.png")
        self.assertEqual(one(icon="https://outro.exemplo/x.svg")["icon"], f"{catalog.SELFHST_ICONS}svg/x.svg")


class Update(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(catalog, "SAVED", Path(tmp.name) / "novo/catalogo.json")
        patch.start()
        self.addCleanup(patch.stop)

    def test_guarda_e_usa_o_catalogo_baixado(self):
        catalog.accept(content({"id": "novo"}), {})
        self.assertEqual(list(catalog.load()[0]), ["novo"])

    def test_copia_guardada_com_defeito_usa_a_do_painel(self):
        catalog.SAVED.parent.mkdir()
        catalog.SAVED.write_text("{")
        self.assertIn("jellyfin", catalog.load()[0])

    def test_catalogo_que_encolheu_demais_e_recusado(self):
        with self.assertRaises(ValueError):
            catalog.accept(content({"id": "a"}), dict.fromkeys("abc"))
        self.assertFalse(catalog.SAVED.exists())

    def fetch(self, status, etag=""):
        def answer(request):
            self.sent = request.headers.get("If-None-Match")
            return httpx.Response(status, content=b"x", headers={"ETag": "novo"})

        async def run():
            async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as client:
                return await catalog.fetch(client, etag)

        return asyncio.run(run())

    def test_so_baixa_quando_muda(self):
        self.assertEqual(self.fetch(200), (b"x", "novo"))
        self.assertEqual(self.fetch(304, "velho"), (None, "velho"))
        self.assertEqual(self.sent, "velho")
        with self.assertRaises(httpx.HTTPStatusError):
            self.fetch(404)


if __name__ == "__main__":
    unittest.main()
