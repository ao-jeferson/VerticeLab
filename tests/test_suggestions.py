"""Sugestões da Loja: python3 -m unittest discover tests"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_data  # noqa: E402
import catalog  # noqa: E402
from suggestions import pick_suggestions  # noqa: E402

CATALOG = [{"id": f"app-{i:02d}", "description": "Um app."} for i in range(50)]


class PickSuggestions(unittest.TestCase):
    def test_sorteia_apps_distintos_do_catalogo(self):
        picked = pick_suggestions(CATALOG, set(), 6)
        self.assertEqual(len({a["id"] for a in picked}), 6)
        self.assertTrue(all(a in CATALOG for a in picked))

    def test_muda_a_cada_chamada(self):
        random.seed(1)
        draws = {tuple(a["id"] for a in pick_suggestions(CATALOG, set(), 6)) for _ in range(5)}
        self.assertEqual(len(draws), 5)

    def test_nao_altera_a_ordem_do_cache(self):
        before = list(CATALOG)
        pick_suggestions(CATALOG, set(), 6)
        self.assertEqual(CATALOG, before)

    def test_deixa_de_fora_os_instalados(self):
        apps = [{"id": "gitea", "description": "Um app."}, {"id": "kavita", "description": "Um app."}]
        self.assertEqual([a["id"] for a in pick_suggestions(apps, {"stack-gitea-1"}, 6)], ["kavita"])

    def test_so_sugere_apps_com_descricao(self):
        apps = [{"id": "microsoft", "description": ""}, {"id": "kavita", "description": "Um app."}]
        self.assertEqual([a["id"] for a in pick_suggestions(apps, set(), 6)], ["kavita"])

    def test_deixa_de_fora_os_marcados_para_nao_sugerir(self):
        apps = [{"id": "dozzle", "description": "Logs.", "suggest": False}, {"id": "kavita", "description": "Livros."}]
        self.assertEqual([a["id"] for a in pick_suggestions(apps, set(), 6)], ["kavita"])

    def test_catalogo_vazio(self):
        self.assertEqual(pick_suggestions([], set(), 6), [])


class CuratedApps(unittest.TestCase):
    """Apps conferidos à mão: cada um tem descrição breve, imagem, porta e pastas."""

    def test_dados_completos(self):
        details = {k: a for k, a in catalog.parse(catalog.BUNDLED.read_bytes()).items() if a["origin"] == "curado"}
        self.assertGreater(len(details), 100)
        for app_id, d in details.items():
            with self.subTest(app_id):
                self.assertTrue(0 < len(d["description"]) <= 90)
                self.assertRegex(d["image"], r"^[a-z0-9./_-]+:[A-Za-z0-9._-]+$")
                self.assertTrue(1 <= d["port"] <= 65535)
                self.assertEqual(app_data.clean(d["volumes"]), d["volumes"])
                self.assertRegex(d.get("user", "1:1"), r"^\d+:\d+$")


if __name__ == "__main__":
    unittest.main()
