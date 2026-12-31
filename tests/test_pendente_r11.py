"""Token de segundo fator pendente no arquivo compartilhado (login_pendente.json).
Lê o mesmo fixture que backend-rs/src/auth.rs usa: os dois lados precisam dar o mesmo resultado.
python3 -m unittest tests.test_pendente_r11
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
FIXTURE = RAIZ / "tests" / "fixtures" / "auth_r11_pendente.json"


class PendenteNoArquivo(unittest.TestCase):
    def setUp(self):
        import auth
        self.auth = auth
        self.dir = Path(tempfile.mkdtemp())
        self.caso = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.arquivo = self.dir / "login_pendente.json"
        self.arquivo.write_text(json.dumps(self.caso["arquivo"]), encoding="utf-8")
        self.patches = [
            mock.patch.object(auth, "PENDING_FILE", self.arquivo),
            mock.patch.object(auth.time, "time", return_value=float(self.caso["agora"])),
            # Código do app fictício: só "123456" vale para a conta de teste.
            mock.patch.object(auth, "check_second_factor", side_effect=lambda user, code: code == "123456"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_casos_do_fixture(self):
        auth = self.auth
        for c in self.caso["casos"]:
            with self.subTest(c["nome"]):
                resultado = auth.take_pending_login(c["token"], c["codigo"])
                self.assertEqual(resultado, c["devolve"])
                pend = json.loads(self.arquivo.read_text(encoding="utf-8"))
                chave = auth._key(c["token"])
                if c["depois"] == "removido":
                    self.assertNotIn(chave, pend)
                elif c["depois"] == "ausente":
                    self.assertNotIn(chave, pend)
                else:
                    self.assertEqual(pend[chave]["attempts"], c["depois"])
                # Reposto a cada caso para não depender da ordem.
                self.arquivo.write_text(json.dumps(self.caso["arquivo"]), encoding="utf-8")

    def test_criacao_grava_no_formato_do_rust(self):
        auth = self.auth
        token = auth.create_pending_login("ana")
        pend = json.loads(self.arquivo.read_text(encoding="utf-8"))
        item = pend[auth._key(token)]
        self.assertEqual(item["user"], "ana")
        self.assertEqual(item["attempts"], 0)
        self.assertEqual(item["expires"], self.caso["agora"] + auth.PENDING_TTL)
        vivos = [v for v in self.caso["arquivo"].values() if v["expires"] > self.caso["agora"]]
        self.assertEqual(len(pend), len(vivos) + 1)  # expirado sai na criação


if __name__ == "__main__":
    unittest.main()
