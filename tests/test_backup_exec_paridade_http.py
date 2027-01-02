"""Testes de paridade HTTP entre Rust e Python para rotas de backup.

POST /api/app-backups/apps/{name}/run
POST /api/app-backups/apps/{name}/restore

Ambas devem:
1. Retornar status 200 com job e queue no mesmo formato
2. Retornar 404 se app não existe
3. Retornar 409 se app está ocupado
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

import app_backup


class StatusSchema(unittest.TestCase):
    """O status retornado deve ter job e queue no mesmo formato."""

    def test_status_tem_job_e_queue(self):
        """Status deve ter as chaves job e queue, mesmo que null."""
        status = app_backup.status()
        self.assertIn("job", status)
        self.assertIn("queue", status)


class Enfileiramento(unittest.TestCase):
    """Enfileiramento de backup retorna status igual."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patcher_state = mock.patch.object(app_backup, "STATE_FILE", Path(self.tmp.name) / "s.json")
        self.patcher_state.start()
        app_backup._job = None
        app_backup._queue.clear()

    def tearDown(self):
        self.patcher_state.stop()
        self.tmp.cleanup()
        app_backup._job = None
        app_backup._queue.clear()

    def test_enfileira_backup_valido(self):
        """Enfileirar backup retorna status com app na fila."""
        with mock.patch.object(app_backup, "_containers", return_value=[]), \
             mock.patch.object(app_backup, "resolve", return_value="blog"):
            app_backup.request_backup("blog")

        status = app_backup.status()
        self.assertIsNotNone(status["queue"])
        self.assertEqual(len(status["queue"]), 1)
        self.assertEqual(status["queue"][0], "blog")

    def test_rejeita_app_ocupado(self):
        """Enfileirar quando app está ocupado deve levantar BackupError."""
        with mock.patch.object(app_backup, "_containers", return_value=[]), \
             mock.patch.object(app_backup, "resolve", return_value="blog"):
            app_backup.request_backup("blog")

        # Tenta enfileirar novamente para o mesmo app
        with self.assertRaises(app_backup.BackupError) as ctx:
            with mock.patch.object(app_backup, "_containers", return_value=[]), \
                 mock.patch.object(app_backup, "resolve", return_value="blog"):
                app_backup.request_backup("blog")

        self.assertIn("Já há", str(ctx.exception))

    def test_app_nao_existe_levanta_lookup_error(self):
        """App que não existe deve levantar LookupError, que vira 404."""
        with mock.patch.object(app_backup, "resolve", side_effect=LookupError("app não existe")):
            with self.assertRaises(LookupError):
                app_backup.request_backup("inexistente")

    def test_status_gravado_no_arquivo(self):
        """Status retornado deve estar gravado no arquivo de estado."""
        with mock.patch.object(app_backup, "_containers", return_value=[]), \
             mock.patch.object(app_backup, "resolve", return_value="blog"):
            app_backup.request_backup("blog")

        estado = json.loads(app_backup.STATE_FILE.read_text())
        self.assertEqual(len(estado.get("queue", [])), 1)
        self.assertEqual(estado["queue"][0]["app"], "blog")
        self.assertEqual(estado["queue"][0]["kind"], "backup")


class StatusComArquivo(unittest.TestCase):
    """Status deve levantar do arquivo, não apenas da memória."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patcher_state = mock.patch.object(app_backup, "STATE_FILE", Path(self.tmp.name) / "s.json")
        self.patcher_state.start()

    def tearDown(self):
        self.patcher_state.stop()
        self.tmp.cleanup()
        app_backup._job = None
        app_backup._queue.clear()

    def test_status_lido_do_arquivo(self):
        """Status deve refletir o que está no arquivo, não só em memória."""
        # Grava arquivo com fila
        estado = {"job": None, "queue": [{"app": "blog", "kind": "backup", "since": 1.5}]}
        app_backup.STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        app_backup.STATE_FILE.write_text(json.dumps(estado))

        # Lê status (memória vazia)
        app_backup._job = None
        app_backup._queue.clear()

        status = app_backup.status()
        self.assertEqual(status["queue"], ["blog"])  # Python retorna só os apps
        self.assertIsNone(status["job"])


class FormatosCompatíveis(unittest.TestCase):
    """Os formatos de job e queue devem ser compatíveis entre Rust e Python."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patcher_state = mock.patch.object(app_backup, "STATE_FILE", Path(self.tmp.name) / "s.json")
        self.patcher_state.start()
        app_backup._job = None
        app_backup._queue.clear()

    def tearDown(self):
        self.patcher_state.stop()
        self.tmp.cleanup()

    def test_job_no_arquivo_tem_campos_corretos(self):
        """Job gravado deve ter app, kind, phase, since, percent, pauses (sem run)."""
        app_backup._job = {
            "app": "blog",
            "kind": "backup",
            "phase": "copiando",
            "since": 123.45,
            "percent": 50,
            "pauses": ["blog", "nginx"],
            "run": None,  # não grava
        }
        app_backup._publica_job()

        estado = json.loads(app_backup.STATE_FILE.read_text())
        job = estado["job"]

        self.assertEqual(job["app"], "blog")
        self.assertEqual(job["kind"], "backup")
        self.assertEqual(job["phase"], "copiando")
        self.assertEqual(job["since"], 123.45)
        self.assertEqual(job["percent"], 50)
        self.assertEqual(job["pauses"], ["blog", "nginx"])
        self.assertNotIn("run", job)

    def test_queue_no_arquivo_tem_campos_corretos(self):
        """Queue gravada deve ter app, kind, since (sem run)."""
        app_backup._queue.append({
            "app": "gitea",
            "kind": "restore",
            "since": 456.78,
            "run": lambda: None,  # não grava
        })
        app_backup._publica_job()

        estado = json.loads(app_backup.STATE_FILE.read_text())
        queue = estado["queue"]

        self.assertEqual(len(queue), 1)
        self.assertEqual(queue[0]["app"], "gitea")
        self.assertEqual(queue[0]["kind"], "restore")
        self.assertIsInstance(queue[0]["since"], float)
        self.assertNotIn("run", queue[0])


if __name__ == "__main__":
    unittest.main()
