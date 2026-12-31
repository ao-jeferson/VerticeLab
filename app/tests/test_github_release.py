"""Widget de versão do GitHub: o nome do repositório é conferido e, sem credencial, a chamada segue sem token.

Rodar dentro de app/: python -m unittest discover -s tests
"""

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import github_release
import home_widgets


class CheckRepoTest(unittest.TestCase):
    def test_aceita_dono_e_repositorio(self):
        self.assertEqual(github_release.check_repo(" verticelab/VerticeLab/ "), "verticelab/VerticeLab")

    def test_recusa_formatos_fora_do_padrao(self):
        for bad in ("", "so-um-nome", "a/b/c", "../etc", "dono/repo.git", "dono/ repo", "https://github.com/a/b"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                github_release.check_repo(bad)


class LatestTest(unittest.TestCase):
    def test_sem_token_nao_manda_autorizacao_e_resume_a_versao(self):
        seen = {}

        class FakeResponse:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"tag_name": "v4.1.0", "name": "4.1.0", "published_at": "2026-12-20T00:00:00Z",
                        "html_url": "https://github.com/x/y/releases/tag/v4.1.0", "prerelease": False, "body": "nao vai"}

        class FakeClient:
            def __init__(self, *a, **k):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return False

            async def get(self, url, headers):
                seen["url"] = url
                seen["headers"] = headers
                return FakeResponse()

        github_release._cache.clear()
        with mock.patch.object(github_release.credentials, "reveal", return_value=""), \
                mock.patch.object(github_release.httpx, "AsyncClient", FakeClient):
            data = asyncio.run(github_release.latest("verticelab/VerticeLab"))
        self.assertEqual(seen["url"], "https://api.github.com/repos/verticelab/VerticeLab/releases/latest")
        self.assertNotIn("Authorization", seen["headers"])
        self.assertEqual(data["tag"], "v4.1.0")
        self.assertNotIn("body", data)


class HomeWidgetGithubTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.patch = mock.patch.object(home_widgets, "FILE", Path(self.dir.name) / "home-widgets.json")
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.dir.cleanup()

    def test_guarda_o_repositorio(self):
        item = home_widgets.add("ana", "github", "Versão", "verticelab/VerticeLab")
        self.assertEqual(item["target"], "verticelab/VerticeLab")

    def test_repositorio_invalido_nao_grava(self):
        with self.assertRaises(ValueError):
            home_widgets.add("ana", "github", "Versão", "nao valido")
        self.assertEqual(home_widgets.read("ana"), [])


if __name__ == "__main__":
    unittest.main()
