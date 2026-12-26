"""Limite de pedidos e bloqueio por país: python3 -m unittest discover tests"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_protection as ap  # noqa: E402
import main  # noqa: E402
from fastapi import HTTPException  # noqa: E402

COMPOSE = """services:
  wiki-db:
    image: postgres:16
    labels:
      - "nota=banco"
  wiki:
    image: wiki:1
    labels:
      - "traefik.enable=true"
      - "traefik.http.routers.wiki.rule=Host(`wiki.exemplo.com`)"
      - "traefik.http.routers.wiki.entrypoints=ENTRADA"
      - "traefik.http.routers.wiki.middlewares=authelia@docker"
"""
TUNNEL, DIRECT = COMPOSE.replace("ENTRADA", "web"), COMPOSE.replace("ENTRADA", "websecure")
PORTS = "services:\n  wiki:\n    image: wiki:1\n    ports: ['8081:80']\n"


def git(*args, cwd):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class Rules(unittest.TestCase):
    def test_paises(self):
        self.assertEqual(ap.countries_of(" br, PT,br"), ["BR", "PT"])
        for bad in ("", "BRA", "B1", "BR;PT", "*"):
            with self.subTest(bad), self.assertRaises(ValueError):
                ap.countries_of(bad)

    def test_bloqueio_sempre_leva_a_api_que_o_plugin_exige(self):
        for direct in (True, False):
            self.assertIn("{ip}", ap.geo_config(["BR"], direct)["plugin.geoblock.api"])

    def test_so_o_tunel_confia_nos_cabecalhos_da_cloudflare(self):
        text = str(ap.geo_config(["BR"], True)) + str(ap.rate_config(True))
        self.assertNotIn("CF-", text)
        self.assertNotIn("Cf-", text)
        self.assertEqual(ap.rate_config(False)["ratelimit.sourceCriterion.requestHeaderName"], "Cf-Connecting-Ip")
        self.assertEqual(ap.geo_config(["BR"], False)["plugin.geoblock.ipGeolocationHttpHeaderField"], "CF-IPCountry")

    def test_ligar_e_desligar_volta_ao_que_era(self):
        labels = yaml.safe_load(TUNNEL)["services"]["wiki"]["labels"]
        on = ap.set_middleware(labels, "wiki", "geoblock", ap.geo_config(["BR"], False))
        on = ap.set_middleware(on, "wiki", "geoblock", ap.geo_config(["PT"], False))
        self.assertIn("traefik.http.routers.wiki.middlewares=authelia@docker,wiki-geoblock@docker", on)
        self.assertEqual(sum("countries" in x for x in on), 1)
        self.assertEqual(sorted(ap.set_middleware(on, "wiki", "geoblock", None)), sorted(labels))

    def test_sem_dominio_ou_yaml_quebrado_nao_ha_o_que_proteger(self):
        for text in (PORTS, "a: [", "", "services:\n  wiki:\n    labels:\n      a: b\n"):
            self.assertFalse(ap.read(text, "wiki")["available"])


class Api(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        work, self.remote = root / "origem", root / "remoto.git"
        for app, text in (("wiki", TUNNEL), ("local", PORTS)):
            (work / "App" / app).mkdir(parents=True)
            (work / "App" / app / "docker-compose.yml").write_text(text)
        git("init", "-b", "main", cwd=work)
        git("add", ".", cwd=work)
        git("commit", "-m", "apps", cwd=work)
        git("clone", "--bare", str(work), str(self.remote), cwd=root)
        for name, value in dict(GIT_REPO_URL=str(self.remote), GIT_BRANCH="main", GITHUB_TOKEN="", REPO_DIR=root / "clone",
                                _clone_failure=(0.0, ""), _require_admin=lambda request: {"username": "chefe"}).items():
            patcher = mock.patch.object(main, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(main, "_komodo_sync_and_deploy", return_value=([], "a" * 24))
        self.deploy = patcher.start()
        self.addCleanup(patcher.stop)

    def save(self, app="wiki", **values):
        return main.set_app_protection(app, main.ProtectionRequest(**values), None)

    def commits(self):
        return len(git("log", "--format=%H", "main", cwd=self.remote).split())

    def test_as_duas_protecoes_em_um_commit_e_um_deploy(self):
        result = self.save(ratelimit=True, geoblock=True, countries="br,pt")
        self.assertEqual((result["status"], result["update_id"]), ("ok", "a" * 24))
        self.assertEqual((self.commits(), self.deploy.call_count), (2, 1))
        self.assertEqual(main.app_protection_state("wiki"),
                         {"available": True, "ratelimit": True, "geoblock": True, "countries": "BR,PT", "direct": False, "data_risk": None})
        self.assertEqual(self.save(ratelimit=True, geoblock=True, countries="BR,PT")["status"], "unchanged")
        self.save()
        state = main.app_protection_state("wiki")
        self.assertEqual((state["ratelimit"], state["geoblock"]), (False, False))

    def test_recusa_sem_gravar(self):
        for app, values, code in (("local", {"ratelimit": True}, 409), ("nada", {"ratelimit": True}, 404),
                                  ("wiki", {"geoblock": True, "countries": "Brasil"}, 400), ("wiki", {"geoblock": True}, 400)):
            with self.subTest(app=app, **values), self.assertRaises(HTTPException) as ctx:
                self.save(app, **values)
            self.assertEqual(ctx.exception.status_code, code)
        self.assertEqual((self.commits(), self.deploy.call_count), (1, 0))

    def test_diferenca_ate_a_versao_escolhida(self):
        old = git("rev-parse", "main", cwd=self.remote).strip()
        self.save(ratelimit=True)
        diff = main.app_diff("wiki", commit=old, to_apply=True)["diff"]
        self.assertIn("-    - traefik.http.middlewares.wiki-ratelimit.ratelimit.average=100", diff)

    def test_reaplicar_pede_o_deploy_sem_criar_commit(self):
        self.assertEqual(main.app_redeploy("wiki", None)["update_id"], "a" * 24)
        self.assertEqual((self.commits(), self.deploy.call_count), (1, 1))
        with self.assertRaises(HTTPException) as ctx:
            main.app_redeploy("nada", None)
        self.assertEqual(ctx.exception.status_code, 404)
        self.deploy.return_value = (["sem resposta"], "")
        with self.assertRaises(HTTPException) as ctx:
            main.app_redeploy("wiki", None)
        self.assertEqual(ctx.exception.status_code, 502)

    def test_reaplicar_avisa_antes_de_apagar_dados_do_container(self):
        with mock.patch.object(main, "_version_risk", return_value={"lost": ["/data"], "hidden": []}):
            with self.assertRaises(HTTPException) as ctx:
                main.app_redeploy("wiki", None)
            with self.assertRaises(HTTPException):
                self.save(ratelimit=True)
            self.assertEqual((ctx.exception.status_code, self.deploy.call_count), (409, 0))
            main.app_redeploy("wiki", None, main.ApplyVersionRequest(accept_data_loss=True))
        self.assertEqual(self.deploy.call_count, 1)


if __name__ == "__main__":
    unittest.main()
