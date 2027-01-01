#!/usr/bin/env python3
"""ntfy falso para o CI de paridade: aceita a publicação e guarda a última, para o harness conferir.

POST em qualquer caminho: responde 200 e guarda o corpo e o cabeçalho Authorization da última publicação.
GET /_ultimo: devolve essa última publicação. Nada disso é impresso em log: o servidor só registra a rota e o status.
Sem chamada externa: é o endereço do próprio CI. Uso: python3 -I tests/ntfy_falso.py --porta 8080
"""
import argparse
import http.server
import json
import threading

ULTIMO = {"caminho": None, "corpo": None, "autorizacao": None}
LOCK = threading.Lock()


class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        tamanho = int(self.headers.get("Content-Length", "0"))
        corpo = self.rfile.read(tamanho).decode("utf-8", "replace")
        with LOCK:
            ULTIMO["caminho"] = self.path
            try:
                ULTIMO["corpo"] = json.loads(corpo) if corpo else None
            except ValueError:
                # Corpo binário (push cifrado): guarda só o tamanho.
                ULTIMO["corpo"] = {"bytes": tamanho}
            ULTIMO["autorizacao"] = self.headers.get("Authorization")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"id":"ci"}')

    def do_GET(self):
        if self.path != "/_ultimo":
            self.send_response(404)
            self.end_headers()
            return
        with LOCK:
            texto = json.dumps(ULTIMO).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(texto)

    def log_message(self, formato, *args):
        # Só a rota e o status, sem corpo nem cabeçalho.
        print(f"{self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--porta", type=int, default=8080)
    args = parser.parse_args()
    http.server.ThreadingHTTPServer(("0.0.0.0", args.porta), Handler).serve_forever()


if __name__ == "__main__":
    main()
