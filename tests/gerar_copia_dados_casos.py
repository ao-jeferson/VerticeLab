"""Gera tests/fixtures/copia_dados_casos.json chamando as funções reais de app/app_data.py.
Entradas: compose gravado (montagens do serviço), pastas de dados e o que já está montado.
Saída: service_mounts, unsaved e copy_commands, como o Python devolve."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_data  # noqa: E402

COMPOSES = {
    "lista": "services:\n  meuapp:\n    image: x\n    volumes:\n      - /srv/stacks/meuapp/app:/var/lib/app\n      - /srv/stacks/meuapp/data:/data:ro\n      - /var/lib/solto\n",
    "dict": "services:\n  meuapp:\n    image: x\n    volumes:\n      - type: bind\n        source: /srv/a\n        target: /dados/\n      - source: /srv/b\n        target: /var/lib/b\n",
    "vazio": "services:\n  meuapp:\n    image: x\n",
    "outro_servico": "services:\n  outro:\n    image: x\n    volumes:\n      - /srv/o:/o\n",
    "invalido": "services: [\n",
}
CASOS = [
    {"nome": "lista", "compose": "lista", "servico": "meuapp", "pastas": ["/var/lib/app", "/data", "/data/sub", "/var/lib/novo"], "app": "meuapp"},
    {"nome": "dict", "compose": "dict", "servico": "meuapp", "pastas": ["/dados", "/var/lib/b", "/x"], "app": "meuapp"},
    {"nome": "vazio", "compose": "vazio", "servico": "meuapp", "pastas": ["/data"], "app": "meuapp"},
    {"nome": "outro servico", "compose": "outro_servico", "servico": "meuapp", "pastas": ["/o"], "app": "meuapp"},
    {"nome": "yaml invalido", "compose": "invalido", "servico": "meuapp", "pastas": ["/data"], "app": "meuapp"},
]

saida = []
for caso in CASOS:
    texto = COMPOSES[caso["compose"]]
    montadas = app_data.service_mounts(texto, caso["servico"])
    faltam = app_data.unsaved(caso["pastas"], montadas)
    comandos = app_data.copy_commands(caso["app"], faltam, montadas) if faltam else []
    saida.append({"nome": caso["nome"], "compose": texto, "servico": caso["servico"], "pastas": caso["pastas"],
                  "app": caso["app"], "montadas": list(montadas.items()), "faltam": faltam, "comandos": comandos})

Path(__file__).parent.joinpath("fixtures", "copia_dados_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for s in saida:
    print(s["nome"], s["montadas"], s["faltam"], len(s["comandos"]))
