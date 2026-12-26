"""Widgets do Início e previsão do tempo: python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import home_widgets  # noqa: E402
import main  # noqa: E402
import weather  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

authn = main.authn
SP = {"name": "São Paulo", "region": "São Paulo, Brasil", "lat": -23.55, "lon": -46.64}
FORECAST = {
    "current": {"temperature_2m": 24.3, "apparent_temperature": 25.1, "relative_humidity_2m": 70, "weather_code": 61, "is_day": 1, "wind_speed_10m": 9.4},
    "daily": {"time": ["2026-12-26", "2026-12-27"], "weather_code": [61, 3], "temperature_2m_max": [27, 29],
              "temperature_2m_min": [19, 20], "precipitation_probability_max": [80, None]},
}


class Widgets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        for obj, name, file in ((authn, "AUTH_FILE", "auth.json"), (authn, "SESSIONS_FILE", "s.json"), (home_widgets, "FILE", "novo/w.json")):
            patcher = mock.patch.object(obj, name, root / file)
            patcher.start()
            self.addCleanup(patcher.stop)
        weather._cache.clear()
        authn.ensure_auth_store()
        authn.create_first_admin("chefe", "Senha!Teste9")
        authn.create_user("ana", "Senha!Teste9", "user")
        self.ana, self.chefe = self.client("ana"), self.client("chefe")

    def client(self, user):
        client = TestClient(main.app)
        client.cookies.set(authn.SESSION_COOKIE, authn.create_session(user))
        return client

    def create(self, client=None, **body):
        r = (client or self.ana).post("/api/widgets", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def ids(self):
        return [w["id"] for w in self.ana.get("/api/widgets").json()["widgets"]]

    def test_cada_usuario_so_ve_e_muda_os_proprios(self):
        note = self.create(kind="notes")
        self.assertEqual(self.chefe.get("/api/widgets").json()["widgets"], [])
        self.assertEqual(self.chefe.delete(f"/api/widgets/{note['id']}").status_code, 404)
        self.assertEqual(self.chefe.put(f"/api/widgets/{note['id']}/note", json={"rev": 0, "text": "x"}).status_code, 404)
        self.assertEqual(self.ids(), [note["id"]])

    def test_ordena_e_remove(self):
        a, b, c = (self.create(kind="notes", title=t)["id"] for t in "abc")
        self.assertEqual([w["id"] for w in self.ana.put("/api/widgets/order", json={"ids": [c, a]}).json()["widgets"]], [c, a, b])
        self.assertEqual(self.ana.delete(f"/api/widgets/{a}").status_code, 200)
        self.assertEqual(self.ids(), [c, b])

    def test_nota_nao_apaga_o_que_outro_aparelho_escreveu(self):
        url = f"/api/widgets/{self.create(kind='notes')['id']}/note"
        self.assertEqual(self.ana.put(url, json={"rev": 0, "title": "Casa", "text": "um\n dois"}).json()["rev"], 1)
        r = self.ana.put(url, json={"rev": 0, "title": "Casa", "text": "outro"})
        self.assertEqual((r.status_code, r.json()["code"]), (409, "conflict"))
        # A mesma gravação repetida, porque a resposta se perdeu, não é conflito.
        self.assertEqual(self.ana.put(url, json={"rev": 0, "title": "Casa", "text": "um\n dois"}).json()["rev"], 1)
        self.assertEqual(self.ana.get("/api/widgets").json()["widgets"][0]["text"], "um\n dois")
        self.assertEqual(self.ana.put(url, json={"rev": 1, "text": "x" * 20_001}).status_code, 400)

    def test_recusa_widget_invalido_e_passa_do_limite(self):
        for body in ({"kind": "weather"}, {"kind": "container"}, {"kind": "weather", "place": {**SP, "lat": 91}}):
            self.assertEqual(self.ana.post("/api/widgets", json=body).status_code, 400, body)
        self.assertEqual(self.create(kind="container", target="db")["id"], self.create(kind="container", target="db")["id"])
        for _ in range(home_widgets.LIMIT - 1):
            self.create(kind="notes")
        self.assertEqual(self.ana.post("/api/widgets", json={"kind": "notes"}).status_code, 400)

    def test_disco_cheio_explica_e_mantem_a_nota(self):
        note = self.create(kind="notes")
        with mock.patch.object(Path, "write_text", side_effect=OSError(28, "No space left")):
            r = self.ana.put(f"/api/widgets/{note['id']}/note", json={"rev": 0, "text": "a"})
        self.assertEqual(r.status_code, 507)
        self.assertEqual(self.ids(), [note["id"]])

    def test_remover_usuario_apaga_os_widgets(self):
        self.create(kind="notes")
        self.assertEqual(self.chefe.delete("/api/users/ana").status_code, 200)
        self.assertEqual(home_widgets.read("ana"), [])

    def test_previsao_usa_cache_e_a_ultima_leitura_sem_internet(self):
        url = f"/api/widgets/{self.create(kind='weather', place=SP)['id']}/weather"
        calls = []

        async def get(_self, address, params):
            calls.append(params)
            if len(calls) > 1:
                raise httpx.ConnectError("sem rede")
            return httpx.Response(200, json=FORECAST, request=httpx.Request("GET", address))

        with mock.patch.object(httpx.AsyncClient, "get", get):
            first = self.ana.get(url).json()
            self.assertEqual((first["temp"], first["days"][1]["rain"]), (24.3, None))
            self.assertEqual(self.ana.get(url).json(), first)
            self.assertEqual(len(calls), 1)
            with mock.patch.object(weather, "FRESH", 0):
                self.assertEqual(self.ana.get(url).json(), first)
                with mock.patch.object(weather, "USABLE", 0):
                    self.assertEqual(self.ana.get(url).status_code, 502)
        self.assertEqual(self.ana.put(url.replace("weather", "place"), json={**SP, "name": "Santos"}).json()["place"]["name"], "Santos")

    def test_busca_de_cidade(self):
        async def get(_self, address, params):
            body = {"results": [{"name": "Santos", "admin1": "São Paulo", "country": "Brasil", "latitude": -23.9, "longitude": -46.3}]}
            return httpx.Response(200, json=body if params["name"] == "santos" else {}, request=httpx.Request("GET", address))

        with mock.patch.object(httpx.AsyncClient, "get", get):
            self.assertEqual(self.ana.get("/api/widgets/places?q=santos").json()["places"][0]["region"], "São Paulo, Brasil")
            self.assertEqual(self.ana.get("/api/widgets/places?q=zzzz").json()["places"], [])


if __name__ == "__main__":
    unittest.main()
