"""python -m unittest tests.test_config_restore"""

import io
import json
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import config_restore


def make_backup(folder: Path, name: str, members: dict[str, bytes]) -> Path:
    path = folder / name
    with tarfile.open(path, "w:gz") as tar:
        for arc, data in members.items():
            info = tarfile.TarInfo(arc)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


GOOD = json.dumps({"users": {"ana": {"password": "x"}}}).encode()


class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.auth = self.dir / "auth.json"
        self.auth.write_text('{"users": {"antigo": {}}}')
        self.lock = threading.Lock()

    def test_restaura_e_guarda_copia(self):
        make_backup(self.dir, "verticelab-1.tar.gz", {"auth.json": GOOD})
        safety = config_restore.restore_auth(self.dir, "verticelab-1.tar.gz", self.auth, self.lock)
        self.assertEqual(self.auth.read_bytes(), GOOD)
        self.assertIn("antigo", safety.read_text())

    def test_nome_com_caminho_e_recusado(self):
        for bad in ("../verticelab-1.tar.gz", "verticelab-1.tar.gz/../x", "outro.tar.gz", ""):
            with self.assertRaises(config_restore.RestoreError):
                config_restore.resolve_backup(self.dir, bad)

    def test_backup_sem_auth_json_e_recusado(self):
        make_backup(self.dir, "verticelab-2.tar.gz", {"outro.txt": b"x"})
        with self.assertRaises(config_restore.RestoreError):
            config_restore.restore_auth(self.dir, "verticelab-2.tar.gz", self.auth, self.lock)
        self.assertIn("antigo", self.auth.read_text())

    def test_forma_inesperada_e_recusada(self):
        make_backup(self.dir, "verticelab-3.tar.gz", {"auth.json": b'{"x": 1}'})
        with self.assertRaises(config_restore.RestoreError):
            config_restore.restore_auth(self.dir, "verticelab-3.tar.gz", self.auth, self.lock)
        self.assertIn("antigo", self.auth.read_text())


if __name__ == "__main__":
    unittest.main()
