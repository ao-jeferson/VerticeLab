"""Gera tests/fixtures/shlex_casos.json: shlex.split (posix) para os casos de aspas e escape. Erro vira None."""
import json
import shlex
from pathlib import Path

ENTRADAS = [
    "a b  c", "echo 'a b'", 'echo "a b"', "a'b c'd", 'x"y z"w', "a\\ b", '"a\\"b"', "'a\\'b'", '"a\\nb"',
    '"a\\\\b"', '"a$b"', "a\\\\", "", "   ", "'aberto", '"aberto', "fim\\", "nginx -g 'daemon off;'",
    'a""b', "''", "x\"\"", "tab\there", "a#b", '"a\\`b"',
]
saida = []
for e in ENTRADAS:
    try:
        esperado = shlex.split(e)
    except ValueError:
        esperado = None
    saida.append({"entrada": e, "esperado": esperado})
Path(__file__).parent.joinpath("fixtures", "shlex_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
