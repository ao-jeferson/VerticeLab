"""[C18] rotas do painel persistidas e [C19] várias rotas por container."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app_route  # noqa: E402
import panel_routes  # noqa: E402


class PanelRoutesTest(unittest.TestCase):
    def test_parse_extras_aceita_subdominio_e_host(self):
        self.assertEqual(panel_routes.parse_extras("home, painel.exemplo.com", "exemplo.com"), ["home", "painel"])
        with self.assertRaises(ValueError):
            panel_routes.parse_extras("vertice", "exemplo.com")
        with self.assertRaises(ValueError):
            panel_routes.parse_extras("home/outro", "exemplo.com")

    def test_overlay_sobrevive_e_some_sem_extras(self):
        with tempfile.TemporaryDirectory() as tmp:
            infra = Path(tmp)
            self.assertTrue(panel_routes.write_overlay(infra, "exemplo.com", ["home"]))
            text = (infra / panel_routes.OVERLAY).read_text()
            self.assertIn("Host(`vertice.exemplo.com`) || Host(`home.exemplo.com`)", text)
            # Regenerar (como o atualizador faz) mantém a rota extra.
            self.assertTrue(panel_routes.write_overlay(infra, "exemplo.com", ["home"]))
            self.assertFalse(panel_routes.write_overlay(infra, "exemplo.com", []))
            self.assertFalse((infra / panel_routes.OVERLAY).exists())

    def test_diagnostico_esperado_x_ativo(self):
        routers = [{"rule": "Host(`vertice.exemplo.com`)", "status": "enabled"}]
        rows = panel_routes.diagnose("exemplo.com", ["home"], routers)
        self.assertTrue(rows[0]["active"] and rows[0]["primary"])
        self.assertFalse(rows[1]["active"])
        self.assertIn("Traefik", rows[1]["problem"])


class AppRoutesTest(unittest.TestCase):
    def test_varias_rotas_principal_porta_https(self):
        routes = app_route.normalize_routes(
            [{"subdomain": "wiki", "port": 8080},
             {"subdomain": "docs", "primary": True, "port": 3000, "https": True}], "exemplo.com")
        labels = app_route.with_routes(
            ["traefik.enable=true", "traefik.http.routers.wiki.rule=Host(`old.exemplo.com`)",
             "traefik.http.routers.wiki.middlewares=authelia@docker", "outra=1"],
            "wiki", routes, direct=False)
        self.assertIn("outra=1", labels)
        self.assertTrue(any("middlewares=authelia@docker" in x for x in labels))
        parsed = app_route.parse_routes(labels, "wiki", "exemplo.com")
        self.assertEqual([(r["subdomain"], r["primary"], r["port"]) for r in parsed],
                         [("docs", True, 3000), ("wiki", False, 8080)])
        self.assertTrue(parsed[0]["https"])

    def test_validacao(self):
        with self.assertRaises(ValueError):
            app_route.normalize_routes([{"subdomain": "wiki"}, {"subdomain": "wiki"}], "exemplo.com")
        with self.assertRaises(ValueError):
            app_route.normalize_routes([{"subdomain": "vertice"}], "exemplo.com")
        with self.assertRaises(ValueError):
            app_route.normalize_routes([{"subdomain": "wiki", "port": 70000}], "exemplo.com")
        with self.assertRaises(ValueError):
            app_route.normalize_routes([], "exemplo.com")

    def test_rota_unica_legada_continua(self):
        routes = app_route.normalize_routes([{"subdomain": "wiki", "port": 8080}], "exemplo.com")
        labels = app_route.with_routes([], "wiki", routes, direct=False)
        self.assertIn("traefik.http.routers.wiki.rule=Host(`wiki.exemplo.com`)", labels)
        self.assertEqual(app_route.parse_routes(labels, "wiki", "exemplo.com")[0]["primary"], True)


if __name__ == "__main__":
    unittest.main()
