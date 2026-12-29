"""Busca com endereços informados pelo usuário: rede interna é recusada, endereço público passa.

Rodar dentro de app/: python -m unittest discover -s tests
"""

import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import safe_fetch


def _resolve(ip):
    return lambda host, port, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]


class CheckUrlTest(unittest.TestCase):
    def test_recusa_rede_interna_por_endereco_literal(self):
        for url in ("http://127.0.0.1/x", "http://10.0.0.5/", "http://192.168.1.1/", "http://169.254.169.254/latest/",
                    "http://[::1]/", "http://172.16.0.9/", "http://0.0.0.0/"):
            with self.subTest(url=url), self.assertRaises(safe_fetch.UnsafeAddress):
                safe_fetch.check_url(url)

    def test_recusa_nome_que_aponta_para_rede_interna(self):
        with mock.patch.object(safe_fetch.socket, "getaddrinfo", _resolve("127.0.0.1")):
            with self.assertRaises(safe_fetch.UnsafeAddress):
                safe_fetch.check_url("https://interno.exemplo/feed")

    def test_recusa_esquema_e_credencial(self):
        for url in ("file:///etc/passwd", "ftp://8.8.8.8/", "https://user:senha@8.8.8.8/"):
            with self.subTest(url=url), self.assertRaises(safe_fetch.UnsafeAddress):
                safe_fetch.check_url(url)

    def test_aceita_endereco_publico(self):
        self.assertEqual(safe_fetch.check_url("https://8.8.8.8/feed.xml"), "https://8.8.8.8/feed.xml")

    def test_host_autorizado_pelo_painel_passa(self):
        self.assertEqual(safe_fetch.check_url("http://nas.local/x", frozenset({"nas.local"})), "http://nas.local/x")


if __name__ == "__main__":
    unittest.main()
