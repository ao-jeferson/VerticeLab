"""Gera tests/fixtures/servidores_remover_casos.json chamando komodo_setup.remove_server REAL, com o
Komodo substituído por mock (lista, apps e remoção falsas). Sem rede. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys
from unittest import mock

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import admin_sync  # noqa: E402
import komodo_setup  # noqa: E402

PERIPHERY = komodo_setup.PERIPHERY_ADDRESS
SERVIDORES = [
    {"id": "id-b", "name": "Servidor B", "info": {"address": "https://192.168.1.20:8120"}},
    {"id": "id-local", "name": "verticelab", "info": {"address": PERIPHERY}},
]
APPS_NO_B = [{"name": "app-x", "info": {"server_id": "id-b"}}, {"name": "app-y", "info": {"server_id": "id-local"}}]
CASOS = [
    ("remove servidor sem apps, pelo nome", "Servidor B", SERVIDORES, []),
    ("remove servidor sem apps, pelo id", "id-b", SERVIDORES, []),
    ("servidor que não existe", "id-zz", SERVIDORES, []),
    ("servidor deste host", "verticelab", SERVIDORES, []),
    ("servidor com apps", "Servidor B", SERVIDORES, APPS_NO_B),
]


class Dummy:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def roda(ref, servidores, stacks):
    gravados = []

    def chamada(client, tipo, nome_tipo, params):
        if nome_tipo == "ListServers":
            return servidores
        if nome_tipo == "ListStacks":
            return stacks
        if nome_tipo == "DeleteServer":
            gravados.append(params)
            return {}
        raise AssertionError(nome_tipo)

    with mock.patch.object(komodo_setup, "_ensure_key", lambda: ("k", "s")), \
         mock.patch.object(komodo_setup, "_client", lambda k, s: Dummy()), \
         mock.patch.object(komodo_setup, "_call", chamada):
        try:
            komodo_setup.remove_server(ref)
            return {"ok": True, "gravado": gravados}
        except admin_sync.KomodoError as exc:
            return {"erro_400": str(exc), "gravado": gravados}


saida = [{"titulo": t, "ref": r, "servidores": s, "stacks": k, "resultado": roda(r, s, k)} for t, r, s, k in CASOS]
destino = RAIZ / "tests" / "fixtures" / "servidores_remover_casos.json"
destino.write_text(json.dumps({"casos": saida}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado", destino)
for c in saida:
    print(" ", c["titulo"], "->", c["resultado"])
