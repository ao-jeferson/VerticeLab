"""[R11] Paridade do segundo fator e da senha com o Rust: mesmo tests/fixtures/auth_r11_casos.json.

O Rust (backend-rs/src/auth_r11.rs) lê o mesmo arquivo. Nada aqui liga rota nova: é só a regra.
Python3 -m unittest discover tests
"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import auth  # noqa: E402
import totp  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "auth_r11_casos.json").read_text(encoding="utf-8"))


class SegundoFatorParidade(unittest.TestCase):
    def test_casos_batem_com_o_python(self):
        for caso in CASOS["totp"]:
            with self.subTest(caso=caso["nome"]):
                got = totp.verify(caso["segredo"], caso["codigo"],
                                  last_counter=caso["ultimo_contador"], now=caso["agora"])
                self.assertEqual(got, caso["esperado"])


class SessaoParidade(unittest.TestCase):
    """Sessões gravadas em sessions.json: o Python carrega só as válidas, e o Rust faz o mesmo."""

    def test_carregamento_e_validade(self):
        from unittest import mock
        sessao = CASOS["sessao"]
        with mock.patch("auth.time.time", return_value=sessao["agora"]):
            with tempfile.TemporaryDirectory() as tmp:
                caminho = Path(tmp) / "sessions.json"
                caminho.write_text(json.dumps(sessao["arquivo"]), encoding="utf-8")
                with mock.patch.object(auth, "SESSIONS_FILE", caminho):
                    carregadas = auth._load_sessions()
        self.assertEqual({k: v[0] for k, v in carregadas.items()}, sessao["validas"])
        for caso in sessao["tokens"]:
            chave = hashlib.sha256(caso["token"].encode("utf-8")).hexdigest()
            self.assertEqual(carregadas.get(chave, (None,))[0], caso["usuario"])

    def test_cookie_de_sessao(self):
        self.assertEqual(CASOS["cookie"]["max_age"], auth.SESSION_TTL)
        self.assertEqual(auth.SESSION_COOKIE, "vl_session")


class BloqueioParidade(unittest.TestCase):
    def test_bloqueio_por_tentativas(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(auth, "FAILURES_FILE", Path(tmp) / "falhas_login.json"):
            for caso in CASOS["bloqueio"]:
                with self.subTest(caso=caso["nome"]):
                    auth.FAILURES_FILE.unlink(missing_ok=True)
                    lista = [caso["agora"] - s for s in caso["falhas_segundos_atras"]]
                    auth.FAILURES_FILE.write_text(json.dumps({"10.0.0.9": lista}), encoding="utf-8")
                    with mock.patch("auth.time.time", return_value=caso["agora"]):
                        self.assertEqual(auth.is_locked("10.0.0.9"), caso["bloqueado"])


class SenhaParidade(unittest.TestCase):
    def test_hash_do_python_e_aceito_e_formato_fixo(self):
        senha = CASOS["senha"]
        self.assertTrue(auth.verify_password(senha["senha"], senha["hash_python"]))
        self.assertFalse(auth.verify_password(senha["errada"], senha["hash_python"]))
        self.assertTrue(senha["hash_python"].startswith("$2b$") or senha["hash_python"].startswith("scrypt$16384$8$1$"))


if __name__ == "__main__":
    unittest.main()


class UsuariosParidade(unittest.TestCase):
    """Grupo 2: mensagens de troca de senha, criação e remoção, geradas pelo próprio app/auth.py."""

    def test_fixture_bate_com_o_python_atual(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import gerar_auth_r11_usuarios as gerador  # noqa: E402
        self.assertEqual(gerador.casos_senha(), CASOS["usuarios"]["troca_senha"])
        self.assertEqual(gerador.casos_criacao(), CASOS["usuarios"]["criacao"])
        self.assertEqual(gerador.casos_remocao(), CASOS["usuarios"]["remocao"])
        self.assertEqual(gerador.casos_limpeza(), CASOS["usuarios"]["limpeza"])
        self.assertEqual(auth.MIN_PASSWORD_LEN, CASOS["usuarios"]["minimo_senha"])


class SegundoFatorCompletoParidade(unittest.TestCase):
    """Grupo 3: ativação, consumo de códigos, token de primeira etapa e desativação."""

    def test_fixture_bate_com_o_python_atual(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import gerar_auth_r11_totp as gerador  # noqa: E402
        self.assertEqual(gerador.ativacao_casos(), CASOS["segundo_fator"]["ativacao"])
        # Os hashes têm sal aleatório: a comparação é do resultado e de cada hash guardado no fixture.
        consumo = gerador.consumo_casos()
        self.assertEqual(consumo["passos"], CASOS["segundo_fator"]["consumo"]["passos"])
        for texto, hash_ in zip(CASOS["segundo_fator"]["consumo"]["recuperacao_em_texto"],
                                CASOS["segundo_fator"]["consumo"]["hashes"]):
            self.assertTrue(auth.verify_password(texto, hash_))
        self.assertEqual(gerador.pendente_casos(), CASOS["segundo_fator"]["pendente"])
        self.assertEqual(gerador.desativacao_casos(), CASOS["segundo_fator"]["desativacao"])


class RecuperacaoParidade(unittest.TestCase):
    """Item 1: recuperação por código enviado. Fixture gerado pelo app/auth.py com código fixo no teste."""

    def test_fixture_bate_com_o_python_atual(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import gerar_auth_r11_recuperacao as gerador  # noqa: E402
        self.assertEqual(gerador.casos_pedido(), CASOS["recuperacao"]["pedido"])
        self.assertEqual(gerador.casos_confirmacao(), CASOS["recuperacao"]["confirmacao"])
        self.assertEqual(auth.RECOVERY_TTL, CASOS["recuperacao"]["ttl"])
        self.assertEqual(auth.RECOVERY_MAX_ATTEMPTS, CASOS["recuperacao"]["max_tentativas"])


class HttpAuthParidade(unittest.TestCase):
    """Item 2: as respostas HTTP do app Python (TestClient) são as que o Rust de teste reproduz."""

    def test_fixture_http_bate_com_o_python_atual(self):
        sys.path.insert(0, str(RAIZ / "scripts"))
        import gerar_auth_r11_http as gerador  # noqa: E402
        atual = gerador.gera()
        esperado = CASOS["http"]
        self.assertEqual(atual["passos"], esperado["passos"])
        self.assertEqual(atual["contador"], esperado["contador"])
