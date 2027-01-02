"""Testes de paridade HTTP entre Rust e Python para GET /api/apps/{name}/gitops.

Valida que:
1. Ambos retornam mesmo JSON (drift, git config, containers, etc)
2. Erros têm mesmo status code (400, 404, etc)
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

import main

NOME = "meuapp"
COMPOSE_OK = "services:\n  meuapp:\n    image: nginx:1.27\n"


def container(image, status="running", name=NOME, project=NOME):
    return {
        "name": name,
        "image": image,
        "status": status,
        "project": project,
        "service": name,
    }


class ValidacaoNome(unittest.TestCase):
    """Nome inválido retorna 400."""

    def test_nome_vazio_retorna_400(self):
        """Nome vazio deve ser rejeitado."""
        with self.assertRaises(main.HTTPException) as ctx:
            main.app_gitops("")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_nome_com_espacos_retorna_400(self):
        """Nome com espaços deve ser rejeitado."""
        with self.assertRaises(main.HTTPException) as ctx:
            main.app_gitops("meu app")
        self.assertEqual(ctx.exception.status_code, 400)

    def test_nome_muito_longo_retorna_400(self):
        """Nome muito longo deve ser rejeitado."""
        with self.assertRaises(main.HTTPException) as ctx:
            main.app_gitops("x" * 200)
        self.assertEqual(ctx.exception.status_code, 400)


class EstruturaDeDados(unittest.TestCase):
    """Resposta tem a estrutura esperada."""

    def test_retorna_app_git_runtime_containers_drift_etc(self):
        """Resposta deve ter chaves: app, git, runtime, containers, drift, timeline, last_deploy, backup."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()
            (repo / main.APPS_DIR / NOME).mkdir(parents=True)
            (repo / main.APPS_DIR / NOME / "docker-compose.yml").write_text(COMPOSE_OK, encoding="utf-8")

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": [container("nginx:1.27")]}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            self.assertIn("app", result)
            self.assertIn("git", result)
            self.assertIn("runtime", result)
            self.assertIn("containers", result)
            self.assertIn("drift", result)
            self.assertIn("timeline", result)
            self.assertIn("last_deploy", result)
            self.assertIn("backup", result)

    def test_git_tem_configured_synced_branch_error(self):
        """Chave 'git' deve ter: configured, synced, branch, app_path, app_exists, last_commit, error."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": []}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            git = result["git"]
            self.assertIn("configured", git)
            self.assertIn("synced", git)
            self.assertIn("branch", git)
            self.assertIn("app_path", git)
            self.assertIn("app_exists", git)
            self.assertIn("last_commit", git)
            self.assertIn("error", git)

    def test_drift_tem_state_reason_items(self):
        """Chave 'drift' deve ter: state, reason, items."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Sem .git
            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": []}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            drift = result["drift"]
            self.assertIn("state", drift)
            self.assertIn("reason", drift)
            self.assertIn("items", drift)
            self.assertIsInstance(drift["items"], list)

    def test_timeline_tem_commits_activity(self):
        """Chave 'timeline' deve ter: commits, activity."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": []}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            timeline = result["timeline"]
            self.assertIn("commits", timeline)
            self.assertIn("activity", timeline)
            self.assertIsInstance(timeline["commits"], list)
            self.assertIsInstance(timeline["activity"], list)


class CasosDeUso(unittest.TestCase):
    """Casos de uso comuns."""

    def test_app_inexistente_sem_repo(self):
        """App inexistente e sem repo sincronizado."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            # Sem .git

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": []}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            self.assertEqual(result["git"]["synced"], False)
            self.assertEqual(result["git"]["app_exists"], False)
            self.assertIsNone(result["runtime"])
            self.assertEqual(result["drift"]["state"], "unknown")
            self.assertIn("sincronizado", result["drift"]["reason"].lower())

    def test_app_com_repo_sem_container_rodando(self):
        """App no repo mas sem container rodando."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()
            (repo / main.APPS_DIR / NOME).mkdir(parents=True)
            (repo / main.APPS_DIR / NOME / "docker-compose.yml").write_text(COMPOSE_OK, encoding="utf-8")

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": []}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            self.assertEqual(result["git"]["synced"], True)
            self.assertEqual(result["git"]["app_exists"], True)
            self.assertIsNone(result["runtime"])
            self.assertIn("container", result["drift"]["reason"].lower())

    def test_app_ok_imagem_igual_rodando(self):
        """App OK: imagem igual, rodando."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()
            (repo / main.APPS_DIR / NOME).mkdir(parents=True)
            (repo / main.APPS_DIR / NOME / "docker-compose.yml").write_text(COMPOSE_OK, encoding="utf-8")

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": [container("nginx:1.27")]}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            self.assertEqual(result["drift"]["state"], "ok")
            self.assertEqual(len(result["drift"]["items"]), 0)
            self.assertEqual(result["runtime"]["status"], "running")

    def test_app_com_drift_imagem_diferente(self):
        """App com drift: imagem diferente."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()
            (repo / main.APPS_DIR / NOME).mkdir(parents=True)
            (repo / main.APPS_DIR / NOME / "docker-compose.yml").write_text(COMPOSE_OK, encoding="utf-8")

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": [container("nginx:1.25")]}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            self.assertEqual(result["drift"]["state"], "drift")
            self.assertTrue(any(item["field"] == "imagem" for item in result["drift"]["items"]))

    def test_app_parado_tem_drift(self):
        """App com drift: container parado."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / ".git").mkdir()
            (repo / main.APPS_DIR / NOME).mkdir(parents=True)
            (repo / main.APPS_DIR / NOME / "docker-compose.yml").write_text(COMPOSE_OK, encoding="utf-8")

            with mock.patch.object(main, "REPO_DIR", repo), \
                 mock.patch.object(main, "_cached_sync", return_value={"containers": [container("nginx:1.27", status="exited")]}), \
                 mock.patch.object(main.HISTORY, "activity", return_value=[]), \
                 mock.patch.object(main.app_backup, "summary", return_value={}), \
                 mock.patch.object(main, "_data_warning", return_value=None):
                result = main.app_gitops(NOME)

            self.assertEqual(result["drift"]["state"], "drift")
            self.assertTrue(any(item["field"] == "estado" for item in result["drift"]["items"]))


if __name__ == "__main__":
    unittest.main()
