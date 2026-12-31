"""Gera tests/fixtures/casa_pastas_casos.json com app_folders.match do Python."""
import json, pathlib, sys
RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_folders  # noqa: E402

def pasta(key, kind, source, uses):
    return {"key": key, "kind": kind, "source": source, "path": source, "uses": uses}

def uso(service, dest):
    return {"service": service, "dest": dest}

CASOS = [
    {
        "nome": "mesmo caminho dentro do serviço",
        "salvas": [pasta("a", "bind", "/srv/x", [uso("web", "/dados")])],
        "atuais": [pasta("b", "bind", "/srv/y", [uso("web", "/dados")]), pasta("c", "bind", "/srv/z", [uso("web", "/outro")])],
    },
    {
        "nome": "caminho mudou, vale a mesma origem do servidor",
        "salvas": [pasta("a", "bind", "/srv/x", [uso("web", "/antigo")])],
        "atuais": [pasta("b", "bind", "/srv/x", [uso("web", "/novo")])],
    },
    {
        "nome": "sem destino: fica em faltando",
        "salvas": [pasta("a", "volume", "vol1", [uso("db", "/var/lib")])],
        "atuais": [pasta("b", "bind", "/srv/y", [uso("web", "/dados")])],
    },
    {
        "nome": "cada pasta atual serve uma vez",
        "salvas": [pasta("a", "bind", "/srv/x", [uso("web", "/dados")]), pasta("b", "bind", "/srv/x2", [uso("web", "/dados")])],
        "atuais": [pasta("c", "bind", "/srv/q", [uso("web", "/dados")])],
    },
]
saida = []
for c in CASOS:
    pares, faltando = app_folders.match(c["salvas"], c["atuais"])
    saida.append({
        "nome": c["nome"],
        "salvas": c["salvas"],
        "atuais": c["atuais"],
        "pares": [[o["key"], a["key"]] for o, a in pares],
        "faltando": [o["key"] for o in faltando],
    })
print(json.dumps(saida, indent=2, ensure_ascii=False))
