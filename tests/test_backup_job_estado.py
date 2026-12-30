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

    def tearDown(self):
        app_backup.STATE_FILE = self._antigo
        app_backup._job = None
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


if __name__ == "__main__":
    unittest.main()
