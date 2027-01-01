"""Operação de backup gravada no arquivo de estado: o que pausa, e o que sobra de um painel que caiu."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_backup  # noqa: E402


class JobNoArquivoDeEstado(unittest.TestCase):
    def setUp(self):
        self._pasta = tempfile.TemporaryDirectory()
        self._antigo = app_backup.STATE_FILE
        app_backup.STATE_FILE = Path(self._pasta.name) / "app-backups.json"
        app_backup._job = None
        app_backup._queue.clear()

    def tearDown(self):
        app_backup.STATE_FILE = self._antigo
        app_backup._job = None
        app_backup._queue.clear()
        self._pasta.cleanup()

    def _estado(self):
        return json.loads(app_backup.STATE_FILE.read_text(encoding="utf-8"))

    def test_job_em_andamento_aparece_no_arquivo_e_some_ao_terminar(self):
        app_backup._job = {"app": "nginx", "kind": "backup", "phase": "copiando", "pauses": ["gitea", "nginx"], "run": None}
        app_backup._publica_job()
        self.assertEqual(self._estado()["job"], {"app": "nginx", "kind": "backup", "phase": "copiando", "pauses": ["gitea", "nginx"]})
        app_backup._job = None
        app_backup._publica_job()
        self.assertIsNone(self._estado()["job"])

    def test_job_que_sobrou_de_um_painel_caido_vira_interrompido(self):
        app_backup.STATE_FILE.write_text(json.dumps({"job": {"app": "nginx", "kind": "backup", "phase": "parando", "pauses": ["nginx"]}}), encoding="utf-8")
        app_backup._limpa_job_interrompido()
        self.assertIsNone(self._estado()["job"])

    def test_fila_e_job_inteiro_vao_ao_arquivo_como_no_status(self):
        app_backup.enqueue("gitea", "backup", lambda: None)
        fila = self._estado()["queue"]
        self.assertEqual([j["app"] for j in fila], ["gitea"])
        self.assertEqual(fila[0]["kind"], "backup")
        self.assertIsInstance(fila[0]["since"], float)
        app_backup._job = {"app": "nginx", "kind": "restore", "phase": "na fila", "since": 1.5, "run": None}
        app_backup.phase("restaurando os dados")
        app_backup.progress(40)
        job = self._estado()["job"]
        self.assertEqual(job, {"app": "nginx", "kind": "restore", "phase": "restaurando os dados", "since": 1.5, "percent": 40})
        status = app_backup.status()
        self.assertEqual({k: v for k, v in status["job"].items() if k != "run"}, job)
        self.assertEqual(status["queue"], [j["app"] for j in self._estado()["queue"]])

    def test_duplicado_na_fila_e_recusado(self):
        app_backup.enqueue("gitea", "backup", lambda: None)
        with self.assertRaises(app_backup.BackupError):
            app_backup.enqueue("gitea", "restore", lambda: None)

    def test_trava_de_arquivo_e_liberada_depois_de_gravar(self):
        app_backup._update(lambda s: s["apps"].setdefault("blog", {}).update(frequency="daily"))
        self.assertFalse(app_backup.STATE_FILE.with_name("app-backups.json.lock").exists())
        self.assertEqual(self._estado()["apps"]["blog"]["frequency"], "daily")


if __name__ == "__main__":
    unittest.main()
