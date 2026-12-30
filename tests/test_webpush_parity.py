"""Paridade do Web Push: o corpo que o Rust gera tem de ser o mesmo que o Python gera e decifra.

Lê tests/fixtures/webpush_casos.json (gerado por tests/gerar_webpush.py). O Rust compara o corpo byte a byte.
"""
import base64
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import http_ece  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "webpush_casos.json").read_text(encoding="utf-8"))


def _b64(texto):
    return base64.urlsafe_b64decode(texto + "=" * (-len(texto) % 4))


class ParidadeDoWebPush(unittest.TestCase):
    def test_corpo_decifra_para_o_texto_do_caso(self):
        for caso in CASOS:
            if "corpo" not in caso:
                continue
            with self.subTest(caso=caso["nome"]):
                ua = ec.derive_private_key(int(caso["ua_escalar"], 16), ec.SECP256R1())
                claro = http_ece.decrypt(_b64(caso["corpo"]), private_key=ua, auth_secret=_b64(caso["auth"]), version="aes128gcm")
                self.assertEqual(claro.decode("utf-8"), caso["texto"])


if __name__ == "__main__":
    unittest.main()
