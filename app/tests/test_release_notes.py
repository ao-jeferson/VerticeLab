"""python -m unittest discover -s tests (dentro de app/)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import release_notes  # noqa: E402

CHANGELOG = """# Changelog

## Não lançado

### Novidades
- Item novo.

## v4.0.0 — pré-lançamento em 26/12/2026

Candidata.

## v3.5.0

- Loja com detalhe.

## v10.0.0
- Sem data.
"""


class SecoesTest(unittest.TestCase):
    def test_separa_proxima_e_versoes(self):
        found = release_notes.sections(CHANGELOG)
        self.assertEqual([s["tag"] for s in found], ["", "v4.0.0", "v3.5.0", "v10.0.0"])
        self.assertTrue(found[0]["proxima"])
        self.assertEqual(found[1]["titulo"], "pré-lançamento em 26/12/2026")
        self.assertIn("Item novo.", found[0]["texto"])
        self.assertNotIn("## v3.5.0", found[1]["texto"])

    def test_releases_ignora_rascunho_e_nome_fora_do_padrao(self):
        lista = [
            {"tag_name": "v4.0.0", "published_at": "2026-12-26T19:00:00Z", "html_url": "https://x/1", "body": "Corpo"},
            {"tag_name": "v9.0.0", "draft": True, "body": "rascunho"},
            {"tag_name": "beta-1", "body": "fora"},
        ]
        self.assertEqual(list(release_notes.releases(lista)), ["v4.0.0"])

    def test_chave_de_ordem(self):
        self.assertGreater(release_notes._key("v4.0.0"), release_notes._key("v3.10.0"))
        self.assertEqual(release_notes._key("nada"), (0, 0, 0))


class MontagemTest(unittest.TestCase):
    def test_junta_changelog_e_releases(self):
        import json
        from unittest import mock

        lista = [
            {"tag_name": "v4.0.0", "published_at": "2026-12-26T19:00:00Z", "html_url": "https://x/4", "body": "Corpo 4"},
            {"tag_name": "v2.0.0", "published_at": "2025-01-01T00:00:00Z", "html_url": "https://x/2", "body": "Só release"},
        ]
        with mock.patch.object(release_notes, "_get", side_effect=lambda url: (CHANGELOG if "raw" in url else json.dumps(lista)).encode()), \
                mock.patch.object(release_notes, "VERSION", "4.0.0"):
            dados = release_notes._build()
        tags = [v["tag"] for v in dados["versoes"]]
        self.assertEqual(tags, ["", "v10.0.0", "v4.0.0", "v3.5.0", "v2.0.0"])
        instalada = [v for v in dados["versoes"] if v["instalada"]]
        self.assertEqual([v["tag"] for v in instalada], ["v4.0.0"])
        self.assertEqual(dados["versoes"][2]["data"], "2026-12-26T19:00:00Z")
        self.assertEqual(dados["versoes"][4]["texto"], "Só release")
        self.assertEqual(dados["erro"], "")


if __name__ == "__main__":
    unittest.main()
