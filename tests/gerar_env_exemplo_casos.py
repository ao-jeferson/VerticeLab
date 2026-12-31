"""Gera tests/fixtures/env_exemplo_casos.json chamando app_options.env_example real (app/app_options.py).
Cada caso guarda as opções de entrada e o texto que o Python devolve. O Rust lê o mesmo JSON."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402

CASOS = [
    {"nome": "sem variaveis", "env": []},
    {"nome": "variaveis comuns", "env": [{"name": "MODO", "value": "prod", "secret": False}, {"name": "PORTA", "value": "8080", "secret": False}]},
    {"nome": "senha fica em branco", "env": [{"name": "SENHA", "value": "segredo-123", "secret": True}, {"name": "USUARIO", "value": "admin", "secret": False}]},
    {"nome": "nome com espacos e valor com sinal", "env": [{"name": "  CHAVE  ", "value": "a=b$c", "secret": False}]},
    {"nome": "valor omitido vira vazio", "env": [{"name": "VAZIO"}]},
]

saida = []
for caso in CASOS:
    opts = app_options.Options(**{"env": caso["env"]})
    saida.append({"nome": caso["nome"], "opcoes": {"env": caso["env"]}, "texto": app_options.env_example(opts)})

destino = Path(__file__).resolve().parent / "fixtures" / "env_exemplo_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"{len(saida)} casos em {destino}")
