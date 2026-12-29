"""python -m unittest discover -s tests (dentro de app/)."""

import datetime
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TMP = tempfile.TemporaryDirectory()
os.environ["VERTICELAB_HOST_INFRA"] = str(Path(TMP.name) / "VerticeLab" / "infra")
os.environ["VERTICELAB_DATA_DIR"] = str(Path(TMP.name) / "dados")
(Path(TMP.name) / "dados").mkdir(parents=True, exist_ok=True)

import panel_update  # noqa: E402
import panel_updater  # noqa: E402


def git(*args: str, cwd: Path) -> str:
    res = subprocess.run(["git", "-c", "user.name=teste", "-c", "user.email=teste@example.com", *args],
                         cwd=cwd, capture_output=True, text=True, check=True)
    return res.stdout.strip()


class VersaoTest(unittest.TestCase):
    def test_tag_valida(self):
        self.assertEqual(panel_update.parse("v4.1.0"), (4, 1, 0))
        self.assertIsNone(panel_update.parse("4.1.0"))
        self.assertIsNone(panel_update.parse("v4.1.0-rc.1"))
        self.assertIsNone(panel_update.parse(None))

    def test_semanal(self):
        agora = datetime.datetime(2026, 12, 26, 12, tzinfo=datetime.timezone.utc)
        self.assertTrue(panel_update.due(None, agora))
        self.assertTrue(panel_update.due("nao-e-data", agora))
        self.assertFalse(panel_update.due("2026-12-22T12:00:00+00:00", agora))
        self.assertTrue(panel_update.due("2026-12-19T11:00:00+00:00", agora))

    def test_recusa_versao_ja_em_uso(self):
        with mock.patch.object(panel_update, "is_clone", return_value=True), \
                mock.patch.object(panel_update, "_read", return_value={"ultima": {"tag": "v0.0.1"}}):
            with self.assertRaises(panel_update.UpdateError):
                panel_update.instalar("v0.0.1", "ana")

    def test_recusa_se_a_versao_mudou(self):
        with mock.patch.object(panel_update, "is_clone", return_value=True), \
                mock.patch.object(panel_update, "_read", return_value={"ultima": {"tag": "v9.9.9"}}):
            with self.assertRaises(panel_update.UpdateError) as ctx:
                panel_update.instalar("v9.9.8", "ana")
            self.assertIn("Verifique de novo", str(ctx.exception))

    def test_recusa_com_backup_em_andamento(self):
        ocupado = {"job": {"app": "gitea"}, "queue": []}
        with mock.patch.object(panel_update, "is_clone", return_value=True), \
                mock.patch.object(panel_update, "_read", return_value={"ultima": {"tag": "v9.9.9"}}), \
                mock.patch.object(panel_update, "_state", return_value={"estado": "concluida"}), \
                mock.patch.object(panel_update.app_backup, "status", return_value=ocupado):
            with self.assertRaises(panel_update.UpdateError) as ctx:
                panel_update.instalar("v9.9.9", "ana")
            self.assertEqual(ctx.exception.status, 409)


class SaudeTest(unittest.TestCase):
    """Espera pelo painel novo: para logo se o container caiu, sem esperar o prazo inteiro."""

    def test_desiste_logo_se_o_container_caiu(self):
        with mock.patch.object(panel_updater, "_estado_do_ui", return_value="exited"), \
                mock.patch.object(panel_updater, "urllib") as urllib_mock, \
                mock.patch.object(panel_updater.time, "sleep") as sleep_mock:
            urllib_mock.request.urlopen.side_effect = OSError("sem resposta")
            self.assertFalse(panel_updater._saudavel("4.0.1"))
            sleep_mock.assert_not_called()

    def test_aceita_quando_responde_com_a_versao(self):
        resposta = mock.MagicMock()
        resposta.__enter__.return_value.read.return_value = b'{"version": "4.0.1"}'
        with mock.patch.object(panel_updater, "_estado_do_ui", return_value="running"), \
                mock.patch.object(panel_updater.urllib.request, "urlopen", return_value=resposta), \
                mock.patch.object(panel_updater.json, "load", return_value={"version": "4.0.1"}):
            self.assertTrue(panel_updater._saudavel("4.0.1"))

    def test_espera_enquanto_esta_rodando_sem_responder(self):
        with mock.patch.object(panel_updater, "HEALTH_SECONDS", 0), \
                mock.patch.object(panel_updater, "_estado_do_ui", return_value="running"), \
                mock.patch.object(panel_updater, "urllib") as urllib_mock:
            urllib_mock.request.urlopen.side_effect = OSError("ainda subindo")
            self.assertFalse(panel_updater._saudavel("4.0.1"))


class GitTest(unittest.TestCase):
    """Usa um clone de verdade: avanço por tag, recusa de alterações e volta."""

    def setUp(self):
        self.repo = Path(tempfile.mkdtemp(dir=TMP.name)) / "VerticeLab"
        self.repo.mkdir(parents=True)
        (self.repo / "infra").mkdir(exist_ok=True)
        (self.repo / "app").mkdir(exist_ok=True)
        (self.repo / "app" / "version.py").write_text('VERSION = "1.0.0"\n')
        git("init", "-q", "-b", "main", cwd=self.repo)
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "v1", cwd=self.repo)
        git("tag", "v1.0.0", cwd=self.repo)
        (self.repo / "app" / "version.py").write_text('VERSION = "1.1.0"\n')
        git("commit", "-q", "-am", "v1.1", cwd=self.repo)
        git("tag", "v1.1.0", cwd=self.repo)
        git("reset", "-q", "--hard", "v1.0.0", cwd=self.repo)
        # O clone precisa de origin para o fetch: aponta para ele mesmo.
        git("remote", "add", "origin", str(self.repo), cwd=self.repo)
        self.antigo = git("rev-parse", "HEAD", cwd=self.repo)
        panel_updater.REPO = self.repo
        panel_updater.GIT = ["git", "-c", "safe.directory=*", "-C", str(self.repo)]

    def test_avanca_para_a_tag(self):
        antigo, nova = panel_updater._git_atualiza("v1.1.0")
        self.assertEqual(antigo, self.antigo)
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.repo), nova)
        panel_updater._git_volta(antigo)
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.repo), self.antigo)

    def test_salva_alteracao_local_e_atualiza(self):
        # Alteração local não é recusada: vai para uma branch de salvamento e a atualização segue.
        panel_updater.ESTADO.clear()
        (self.repo / "app" / "version.py").write_text('VERSION = "x"\n')
        antigo, nova = panel_updater._git_atualiza("v1.1.0")
        self.assertEqual(antigo, self.antigo)
        self.assertEqual(git("rev-parse", "HEAD", cwd=self.repo), nova)
        branch = panel_updater.ESTADO["salvo"]["branch"]
        self.assertTrue(git("branch", "--list", branch, cwd=self.repo).strip())

    def test_recusa_tag_inexistente(self):
        with self.assertRaises(panel_updater.Falha):
            panel_updater._git_atualiza("v7.7.7")

    def test_recusa_quando_o_clone_esta_a_frente(self):
        (self.repo / "app" / "extra.txt").write_text("a mais\n")
        git("add", "-A", cwd=self.repo)
        git("commit", "-q", "-m", "a mais", cwd=self.repo)
        with self.assertRaises(panel_updater.Falha) as ctx:
            panel_updater._git_atualiza("v1.1.0")
        self.assertIn("commits que a versão nova não tem", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()


def test_is_clone_aceita_flag_do_env(monkeypatch, tmp_path):
    # O container não enxerga o .git ao lado de infra/: a flag do install.sh vale.
    monkeypatch.setenv("VERTICELAB_CLONE", "1")
    monkeypatch.setattr(panel_update.infra_apply, "infra_dir", lambda: tmp_path / "infra")
    assert panel_update.is_clone() is True


def test_verificacao_antiga_e_recente(monkeypatch):
    agora = panel_update._now()
    monkeypatch.setattr(panel_update, "_now", lambda: agora)
    recente = (agora - panel_update.datetime.timedelta(minutes=10)).isoformat()
    antiga = (agora - panel_update.datetime.timedelta(hours=2)).isoformat()
    assert panel_update._velha(None) is True
    assert panel_update._velha(recente) is False
    assert panel_update._velha(antiga) is True
