"""Limite de tentativas de login no arquivo compartilhado (falhas_login.json).
Lê o mesmo fixture que backend-rs/src/auth.rs: os dois lados precisam dar o mesmo resultado.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
FIXTURE = RAIZ / "tests" / "fixtures" / "auth_r11_falhas.json"


class FalhasNoArquivo(unittest.TestCase):
    def test_casos_do_fixture(self):
        import auth
        caso_todo = json.loads(FIXTURE.read_text(encoding="utf-8"))
        agora = caso_todo["agora"]
        for caso in caso_todo["casos"]:
            with self.subTest(caso["nome"]):
                dir_ = Path(tempfile.mkdtemp())
                arquivo = dir_ / "falhas_login.json"
                antes = {ip: [agora + d for d in ds] for ip, ds in caso["antes"].items()}
                arquivo.write_text(json.dumps(antes), encoding="utf-8")
                try:
                    with mock.patch.object(auth, "FAILURES_FILE", arquivo), \
                            mock.patch.object(auth.time, "time", return_value=float(agora)):
                        if caso["acao"] == "bloqueado":
                            resultado = auth.is_locked(caso["ip"])
                        elif caso["acao"] == "registra":
                            auth.register_failure(caso["ip"])
                            resultado = None
                        else:
                            auth.clear_failures(caso["ip"])
                            resultado = None
                    self.assertEqual(resultado, caso["devolve"])
                    depois = json.loads(arquivo.read_text(encoding="utf-8"))
                    esperado = {ip: [agora + d for d in ds] for ip, ds in caso["depois"].items()}
                    self.assertEqual(depois, esperado)
                finally:
                    shutil.rmtree(dir_, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
