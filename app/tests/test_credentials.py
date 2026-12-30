"""Chaves e credenciais: o valor não sai da listagem, e a gravação só aceita nomes e valores válidos.

Rodar dentro de app/: python -m unittest discover -s tests
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import credentials


class FakeStore:
    def __init__(self):
        self.rows = {}

    def get_config(self):
        return dict(self.rows)

    def set_config(self, values):
        self.rows.update(values)

    def delete_key(self, key):
        self.rows.pop(key, None)


class CredentialsTest(unittest.TestCase):
    def setUp(self):
        self.store = FakeStore()
        patcher = mock.patch.object(credentials, "setupdb", self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_listing_never_contains_values(self):
        credentials.save("github_token", "ghp_segredo123", "", "admin")
        credentials.save("minha_api", "abc-999", "API externa", "admin")
        items = credentials.list_items()
        self.assertTrue(all("value" not in item for item in items))
        self.assertIn("ghp_segredo123", self.store.rows.values())  # guardado, mas fora da listagem
        github = next(item for item in items if item["name"] == "github_token")
        self.assertTrue(github["has_value"])
        self.assertEqual(github["updated_by"], "admin")
        custom = next(item for item in items if item["name"] == "minha_api")
        self.assertEqual(custom["label"], "API externa")
        self.assertTrue(custom["custom"])

    def test_github_token_keeps_its_existing_key(self):
        credentials.save("github_token", "ghp_x", "", "admin")
        self.assertEqual(self.store.rows["github_token"], "ghp_x")

    def test_changing_records_actor_not_value(self):
        credentials.save("github_token", "ghp_antigo", "", "ana")
        credentials.save("github_token", "ghp_novo", "", "beto")
        meta = credentials._meta(self.store.get_config(), "github_token")
        self.assertEqual(meta["updated_by"], "beto")
        self.assertNotIn("ghp_novo", str(meta))

    def test_empty_value_clears_but_keeps_item(self):
        credentials.save("minha_api", "abc-999", "", "admin")
        credentials.save("minha_api", "", "", "admin")
        item = next(i for i in credentials.list_items() if i["name"] == "minha_api")
        self.assertFalse(item["has_value"])

    def test_delete_builtin_is_refused_and_custom_is_removed(self):
        credentials.save("github_token", "ghp_x", "", "admin")
        with self.assertRaises(ValueError):
            credentials.delete("github_token")
        credentials.save("minha_api", "abc-999", "", "admin")
        credentials.delete("minha_api")
        self.assertNotIn("cred:minha_api", self.store.rows)
        self.assertNotIn("credmeta:minha_api", self.store.rows)

    def test_names_and_values_are_validated(self):
        for bad in ["", "AB", "com espaco", "../x", "x" * 42]:
            with self.assertRaises(ValueError, msg=bad):
                credentials.validate(bad, "v", "")
        with self.assertRaises(ValueError):
            credentials.validate("minha_api", "linha1\nlinha2", "")
        with self.assertRaises(ValueError):
            credentials.validate("minha_api", "v" * 5000, "")
        self.assertEqual(credentials.validate("minha_api", "  abc  ", ""), "abc")

    def test_reveal_returns_saved_value(self):
        credentials.save("minha_api", "abc-999", "", "admin")
        self.assertEqual(credentials.reveal("minha_api"), "abc-999")


if __name__ == "__main__":
    unittest.main()


class IaKeysTest(unittest.TestCase):
    """Chaves da IA (IA 4): ficam no módulo de credenciais, nunca voltam para a tela."""

    def setUp(self):
        self.store = FakeStore()
        patcher = mock.patch.object(credentials, "setupdb", self.store)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_ia_keys_are_listed_without_value(self):
        credentials.save("ia_openai", "sk-segredo-ia-999", "", "admin")
        by_name = {item["name"]: item for item in credentials.list_items()}
        self.assertIn("ia_openai", by_name)
        self.assertIn("ia_claude", by_name)
        self.assertTrue(by_name["ia_openai"]["has_value"])
        self.assertFalse(by_name["ia_claude"]["has_value"])
        self.assertFalse(by_name["ia_claude"]["reveal_allowed"])
        self.assertTrue(by_name["github_token"]["reveal_allowed"])
        self.assertNotIn("sk-segredo-ia-999", repr(credentials.list_items()))

    def test_ia_key_cannot_be_revealed_even_after_saving(self):
        credentials.save("ia_claude", "sk-ant-segredo", "", "admin")
        with self.assertRaises(ValueError):
            credentials.reveal("ia_claude")
        self.assertEqual(self.store.rows["ia_claude"], "sk-ant-segredo")

    def test_ia_key_can_be_replaced_and_cleared(self):
        credentials.save("ia_openai", "primeira", "", "admin")
        credentials.save("ia_openai", "", "", "admin")
        self.assertNotIn("ia_openai", self.store.rows)
        items = {item["name"]: item for item in credentials.list_items()}
        self.assertFalse(items["ia_openai"]["has_value"])

