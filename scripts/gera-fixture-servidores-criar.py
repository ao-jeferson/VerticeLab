"""Gera tests/fixtures/servidores_criar_casos.json chamando komodo_setup.add_server REAL, com o Komodo
substituído por mock (lista e criação falsas). Sem rede. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import admin_sync  # noqa: E402
import komodo_setup  # noqa: E402

CASOS = [
    ("cadastro novo", "Servidor B", "https://192.168.1.20:8120", []),
    ("endereço com barra final", "Servidor C", "https://192.168.1.21:8120/", []),
    ("nome já existe", "Servidor B", "https://192.168.1.22:8120", [{"name": "Servidor B", "info": {"address": "https://x:8120"}}]),
    ("endereço já cadastrado", "Servidor D", "https://192.168.1.20:8120", [{"name": "Outro", "info": {"address": "https://192.168.1.20:8120"}}]),
    ("nome inválido", "-ruim", "https://192.168.1.23:8120", []),
    ("endereço sem http", "Servidor E", "192.168.1.24:8120", []),
]


class Dummy:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def roda(nome, endereco, servidores):
    gravados = []

    def chamada(client, tipo, nome_tipo, params):
        if nome_tipo == "ListServers":
            return servidores
        if nome_tipo == "CreateServer":
            gravados.append(params)
            return {"_id": {"$oid": "novo-id"}}
        raise AssertionError(nome_tipo)

    with mock.patch.object(komodo_setup, "_ensure_key", lambda: ("k", "s")), \
         mock.patch.object(komodo_setup, "_client", lambda k, s: Dummy()), \
         mock.patch.object(komodo_setup, "_call", chamada):
        try:
            return {"id": komodo_setup.add_server(nome, endereco), "gravado": gravados}
        except admin_sync.KomodoError as exc:
            return {"erro_400": str(exc), "gravado": gravados}


saida = [{"titulo": t, "nome": n, "endereco": e, "servidores": s, "resultado": roda(n, e, s)} for t, n, e, s in CASOS]
destino = RAIZ / "tests" / "fixtures" / "servidores_criar_casos.json"
destino.write_text(json.dumps({"casos": saida}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado", destino)
for c in saida:
    print(" ", c["titulo"], "->", c["resultado"])
