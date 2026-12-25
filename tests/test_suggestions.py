"""Sugestões da Loja: python3 -m unittest discover tests"""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from suggestions import is_self_hosted, pick_suggestions  # noqa: E402

CATALOG = [{"id": f"app-{i:02d}", "self_hosted": True} for i in range(50)]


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
        apps = [{"id": "gitea", "self_hosted": True}, {"id": "kavita", "self_hosted": True}]
        self.assertEqual([a["id"] for a in pick_suggestions(apps, {"stack-gitea-1"}, 6)], ["kavita"])

    def test_deixa_de_fora_marcas_que_nao_sao_apps(self):
        apps = [{"id": "microsoft", "self_hosted": False}, {"id": "kavita", "self_hosted": True}]
        self.assertEqual([a["id"] for a in pick_suggestions(apps, set(), 6)], ["kavita"])

    def test_catalogo_vazio(self):
        self.assertEqual(pick_suggestions([], set(), 6), [])


class SelfHosted(unittest.TestCase):
    def test_le_a_categoria_do_indice(self):
        self.assertTrue(is_self_hosted("Self-Hosted"))
        self.assertTrue(is_self_hosted("Other,Self-Hosted"))
        self.assertFalse(is_self_hosted("Other"))
        self.assertFalse(is_self_hosted(None))


if __name__ == "__main__":
    unittest.main()
