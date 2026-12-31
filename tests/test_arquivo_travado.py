"""Trava entre processos das sessões: dois processos gravando ao mesmo tempo não perdem sessão.
python3 -m unittest discover tests
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
APP = RAIZ / "app"
TRABALHADOR = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
import auth
auth.SESSIONS_FILE = Path(sys.argv[2])
for _ in range(int(sys.argv[3])):
    auth.create_session("jef")
"""


class DoisProcessosGravando(unittest.TestCase):
    def test_nenhuma_sessao_se_perde(self):
        with tempfile.TemporaryDirectory() as tmp:
            arquivo = Path(tmp) / "sessions.json"
            n = 25
            procs = [subprocess.Popen([sys.executable, "-c", TRABALHADOR, str(APP), str(arquivo), str(n)])
                     for _ in range(2)]
            for p in procs:
                self.assertEqual(p.wait(timeout=120), 0)
            gravadas = json.loads(arquivo.read_text(encoding="utf-8"))
            self.assertEqual(len(gravadas), 2 * n)
            self.assertFalse((arquivo.with_name(arquivo.name + ".lock")).exists())


if __name__ == "__main__":
    unittest.main()
