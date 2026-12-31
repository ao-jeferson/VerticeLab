"""Gera tests/fixtures/imagens_compose_casos.json: compose_check.images (imagens distintas, na ordem do arquivo)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import compose_check  # noqa: E402

CASOS = [
    "services:\n  a:\n    image: nginx:alpine\n  b:\n    image: redis\n  c:\n    image: nginx:alpine\n",
    "services:\n  a:\n    build: .\n  b:\n    image: \"\"\n  c:\n    image: postgres:16\n",
    "services:\n  a:\n    image: x:1\n  b: {}\n",
    "services: {}\n",
]
saida = [{"entrada": c, "esperado": compose_check.images(c)} for c in CASOS]
Path(__file__).parent.joinpath("fixtures", "imagens_compose_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
