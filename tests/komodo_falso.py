"""Komodo falso do CI de paridade: responde POST /execute/<Tipo> e /read/<Tipo> com 200 {}.
Não guarda segredo nem valor real: as credenciais do teste chegam só pelos cabeçalhos e não são gravadas.
Tipos em KOMODO_FALHAS (separados por vírgula) respondem 500, para testar o aviso.
Cada chamada sai numa linha de stdout: método, caminho, tipo e chaves do corpo (sem valores)."""
import argparse
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FALHAS = {t for t in os.getenv("KOMODO_FALHAS", "").split(",") if t}


class Handler(BaseHTTPRequestHandler):
    def _responde(self):
        tamanho = int(self.headers.get("Content-Length") or 0)
        corpo = self.rfile.read(tamanho) if tamanho else b""
        try:
            dados = json.loads(corpo or b"{}")
        except json.JSONDecodeError:
            dados = {}
        tipo = self.path.rstrip("/").rsplit("/", 1)[-1]
        chaves = sorted(dados) if isinstance(dados, dict) else []
        print(f"{self.command} {self.path} tipo={tipo} chaves={chaves}", flush=True)
        if tipo in FALHAS:
            self._envia(500, {"error": "falha simulada"})
        else:
            self._envia(200, {})

    def _envia(self, status, corpo):
        bruto = json.dumps(corpo).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(bruto)))
        self.end_headers()
        self.wfile.write(bruto)

    do_POST = _responde
    do_GET = _responde

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--porta", type=int, default=9120)
    args = parser.parse_args()
    ThreadingHTTPServer(("0.0.0.0", args.porta), Handler).serve_forever()
    sys.exit(0)
