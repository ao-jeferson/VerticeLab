"""Gera tests/fixtures/variaveis_compose_casos.json a partir de compose_check.variables (Python)."""
import json
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import compose_check  # noqa: E402

CASOS = [
    "services:\n  meuapp:\n    image: x\n    environment:\n      A: ${SENHA?obrigatoria}\n      B: ${PORTA:-80}\n      C: $USUARIO\n",
    "services:\n  meuapp:\n    image: x\n    command: echo $$HOME ${VAZIA-x} ${NADA:+y}\n",
    "services:\n  meuapp:\n    image: x\n    labels:\n      - \"nome=${NOME}\"\n      - \"nome2=${NOME:?falta}\"\n",
    "services: {}\n",
    "services:\n  meuapp:\n    image: x\n",
]
saida = [{"entrada": c, "esperado": compose_check.variables(c)} for c in CASOS]
Path(__file__).parent.joinpath("fixtures", "variaveis_compose_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
