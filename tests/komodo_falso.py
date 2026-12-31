#!/usr/bin/env python3
"""Komodo falso para o CI de paridade: respostas fixas para as chamadas de leitura.

Só responde POST /read/<Tipo> com as chaves X-API-KEY e X-API-SECRET. Sem elas, 401.
Nenhum valor de chave é gravado em log: o servidor só imprime a rota e o status.
Uso: python3 tests/komodo_falso.py --porta 9120 --respostas tests/fixtures/komodo_falso_respostas.json
"""
import argparse
import http.server
import json
import sys

CHAVE_ESPERADA = "chave-ci"
SEGREDO_ESPERADO = "segredo-ci"


class Handler(http.server.BaseHTTPRequestHandler):
    respostas: dict = {}

    def do_POST(self):
        partes = self.path.strip("/").split("/")
        if len(partes) != 2 or partes[0] != "read":
            self._responde(404, {"erro": "rota desconhecida"})
            return
        if self.headers.get("X-API-KEY") != CHAVE_ESPERADA or self.headers.get("X-API-SECRET") != SEGREDO_ESPERADO:
            self._responde(401, {"erro": "credencial inválida"})
            return
        tamanho = int(self.headers.get("Content-Length") or 0)
        if tamanho:
            self.rfile.read(tamanho)
        tipo = partes[1]
        if tipo not in self.respostas:
            self._responde(404, {"erro": f"tipo {tipo} sem resposta fixa"})
            return
        self._responde(200, self.respostas[tipo])

    def _responde(self, status, corpo):
        dados = json.dumps(corpo).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, formato, *args):
        # Só a rota e o status, nunca cabeçalhos.
        sys.stderr.write(f"komodo-falso {self.command} {self.path.split('?')[0]}\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--porta", type=int, default=9120)
    parser.add_argument("--respostas", required=True)
    args = parser.parse_args()
    with open(args.respostas, encoding="utf-8") as arquivo:
        Handler.respostas = json.load(arquivo)
    http.server.ThreadingHTTPServer(("0.0.0.0", args.porta), Handler).serve_forever()


if __name__ == "__main__":
    main()
