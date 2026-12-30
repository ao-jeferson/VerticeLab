"""API de routers do Traefik, no formato real, para a comparação ao vivo das rotas.

Serve /api/http/routers numa porta local. Inclui um router de arquivo, um sem Host(...) e dois de app
(um com ratelimit), que o from_routers tem de filtrar ou montar igual nos dois lados.
Uso: python3 tests/servidor_traefik_falso.py 18080
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

ROUTERS = [
    {"provider": "docker", "name": "wiki@docker", "rule": "Host(`wiki.teste.invalid`)",
     "middlewares": ["wiki-ratelimit@docker"]},
    {"provider": "docker", "name": "api@docker", "rule": "Host(`api.teste.invalid`)", "middlewares": []},
    {"provider": "file", "name": "arquivo@file", "rule": "Host(`arquivo.teste.invalid`)", "middlewares": []},
    {"provider": "docker", "name": "redir@docker", "rule": "PathPrefix(`/`)", "middlewares": []},
]


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/api/http/routers":
            self.send_response(404)
            self.end_headers()
            return
        corpo = json.dumps(ROUTERS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(sys.argv[1])), Handler).serve_forever()
