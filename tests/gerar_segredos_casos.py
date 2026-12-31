"""Gera tests/fixtures/segredos_casos.json chamando app_options.secrets real (app/app_options.py).
Guarda as opções de entrada e a lista de (nome, valor) que o Python devolve, na ordem do dict."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402

CASOS = [
    {"nome": "sem segredo", "env": [{"name": "MODO", "value": "prod", "secret": False}]},
    {"nome": "segredo com valor", "env": [{"name": "SENHA", "value": "x-123", "secret": True}]},
    {"nome": "segredo em branco nao entra", "env": [{"name": "SENHA", "value": "", "secret": True}]},
    {"nome": "nome repetido: ultimo valor, primeira posicao", "env": [
        {"name": "A", "value": "1", "secret": True}, {"name": "B", "value": "2", "secret": True}, {"name": "A", "value": "3", "secret": True}]},
    {"nome": "espacos no nome", "env": [{"name": " TOKEN ", "value": "t", "secret": True}]},
]

saida = []
for caso in CASOS:
    opts = app_options.Options(**{"env": caso["env"]})
    pares = [[nome, valor] for nome, valor in app_options.secrets(opts).items()]
    saida.append({"nome": caso["nome"], "opcoes": {"env": caso["env"]}, "segredos": pares})

destino = Path(__file__).resolve().parent / "fixtures" / "segredos_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"{len(saida)} casos em {destino}")
