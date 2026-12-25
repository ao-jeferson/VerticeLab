"""O clone do repositório de apps some quando o painel é recriado: python -m unittest discover -s tests (dentro de app/)."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


class AppsRepoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.remote = self.root / "remoto"
        app = self.remote / "App" / "gitea"
        app.mkdir(parents=True)
        git("init", "-b", "main", cwd=self.remote)
        (app / "docker-compose.yml").write_text("services: {}\n")
        git("add", ".", cwd=self.remote)
        git("commit", "-m", "feat(app): publica gitea", cwd=self.remote)
        self.use(GIT_REPO_URL=str(self.remote), GIT_BRANCH="main", GITHUB_TOKEN="", REPO_DIR=self.root / "clone", _clone_failure=(0.0, ""))

    def use(self, **values):
        for name, value in values.items():
            patcher = mock.patch.object(main, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_baixa_o_repositorio_que_falta_ao_pedir_as_versoes(self):
        main._app_repo_ready("gitea")
        self.assertEqual([v["subject"] for v in main._app_versions("gitea")], ["feat(app): publica gitea"])

    def test_sem_repositorio_configurado_diz_que_falta_configurar(self):
        self.use(GIT_REPO_URL="")
        with self.assertRaises(HTTPException) as ctx:
            main._app_repo_ready("gitea")
        self.assertEqual(ctx.exception.status_code, 409)

    def test_clone_que_falha_avisa_e_nao_repete_a_cada_pedido(self):
        self.use(GIT_REPO_URL=str(self.root / "nao-existe"))
        with mock.patch.object(main, "_sync_apps_repo", side_effect=main._sync_apps_repo) as sync:
            for _ in range(2):
                with self.assertRaises(HTTPException) as ctx:
                    main._app_repo_ready("gitea")
                self.assertEqual(ctx.exception.status_code, 502)
        self.assertEqual(sync.call_count, 1)
        self.assertFalse(main.REPO_DIR.exists())


if __name__ == "__main__":
    unittest.main()
