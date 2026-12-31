"""[R11] Paridade do segundo fator e da senha com o Rust: mesmo tests/fixtures/auth_r11_casos.json.

O Rust (backend-rs/src/auth_r11.rs) lê o mesmo arquivo. Nada aqui liga rota nova: é só a regra.
Python3 -m unittest discover tests
"""
import json
import sys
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


class SenhaParidade(unittest.TestCase):
    def test_hash_do_python_e_aceito_e_formato_fixo(self):
        senha = CASOS["senha"]
        self.assertTrue(auth.verify_password(senha["senha"], senha["hash_python"]))
        self.assertFalse(auth.verify_password(senha["errada"], senha["hash_python"]))
        self.assertTrue(senha["hash_python"].startswith("scrypt$16384$8$1$"))


if __name__ == "__main__":
    unittest.main()
