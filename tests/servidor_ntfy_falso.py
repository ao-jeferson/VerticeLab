"""Servidor de ntfy falso para a troca do avaliador: anota cada aviso recebido numa linha JSON.

Uso: python3 tests/servidor_ntfy_falso.py PORTA ARQUIVO_DE_AVISOS
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        corpo = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        with open(sys.argv[2], "a", encoding="utf-8") as arq:
            arq.write(corpo.decode("utf-8") + "\n")
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
