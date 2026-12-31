"""Sessões compartilhadas com outro processo (o Rust, em extinção do Python). python3 -m unittest discover tests

O Python lê sessions.json quando o token não está na memória, e mescla o arquivo antes de gravar.
Assim uma sessão criada fora não some, e uma sessão encerrada fora não volta.
"""
import hashlib
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import auth  # noqa: E402


def chave(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class SessoesCompartilhadas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.arq_sessoes = base / "sessions.json"
        self.arq_auth = base / "auth.json"
        self.arq_auth.write_text(json.dumps({"users": {"jef": {
            "password": auth.hash_password("senha-r11-sessoes"), "role": "admin",
            "must_change_password": False, "created_at": 1, "language": "en"}}}), encoding="utf-8")
        self.patches = [
            mock.patch.object(auth, "SESSIONS_FILE", self.arq_sessoes),
            mock.patch.object(auth, "AUTH_FILE", self.arq_auth),
            mock.patch("auth.time.time", return_value=1_700_000_000.0),
        ]
        for p in self.patches:
            p.start()
        auth._sessions.clear()
        auth._known_sessions.clear()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        auth._sessions.clear()
        auth._known_sessions.clear()
        self.tmp.cleanup()

    def grava_fora(self, token, usuario="jef", expira=None):
        """Simula o Rust gravando uma sessão no mesmo arquivo."""
        atual = json.loads(self.arq_sessoes.read_text(encoding="utf-8")) if self.arq_sessoes.exists() else {}
        atual[chave(token)] = [usuario, expira or (time.time() + 3600)]
        self.arq_sessoes.write_text(json.dumps(atual), encoding="utf-8")

    def arquivo(self):
        return json.loads(self.arq_sessoes.read_text(encoding="utf-8"))

    def test_sessao_criada_fora_vale_no_python(self):
        self.grava_fora("token-do-rust-r11")
        user = auth.user_from_token("token-do-rust-r11")
        self.assertIsNotNone(user)
        self.assertEqual(user["username"], "jef")

    def test_sessao_expirada_fora_nao_vale(self):
        self.grava_fora("token-vencido-r11", expira=1_700_000_000.0 - 1)
        self.assertIsNone(auth.user_from_token("token-vencido-r11"))

    def test_gravar_no_python_nao_apaga_sessao_de_fora(self):
        self.grava_fora("token-do-rust-r11")
        token_python = auth.create_session("jef")
        arquivo = self.arquivo()
        self.assertIn(chave("token-do-rust-r11"), arquivo)
        self.assertIn(chave(token_python), arquivo)

    def test_encerrada_fora_nao_volta_ao_gravar(self):
        token = auth.create_session("jef")
        self.assertIsNotNone(auth.user_from_token(token))
        # outro processo encerra a sessão
        arquivo = self.arquivo()
        arquivo.pop(chave(token))
        self.arq_sessoes.write_text(json.dumps(arquivo), encoding="utf-8")
        auth.create_session("jef")  # qualquer gravação do Python
        self.assertNotIn(chave(token), self.arquivo())
        self.assertIsNone(auth.user_from_token(token))

    def test_logout_no_python_continua_valendo(self):
        token = auth.create_session("jef")
        auth.destroy_session(token)
        self.assertIsNone(auth.user_from_token(token))
        self.assertNotIn(chave(token), self.arquivo())


if __name__ == "__main__":
    unittest.main()
