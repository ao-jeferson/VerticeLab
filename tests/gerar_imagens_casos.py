"""Gera tests/fixtures/imagens_servico_casos.json com app/recursos_app.py service_images().

Rodar na raiz: python3 tests/gerar_imagens_casos.py. Paridade no Rust: backend-rs/src/recursos_app.rs.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import recursos_app  # noqa: E402

CASOS = [
    ("dois serviços", "services:\n  app:\n    image: nginx:1\n  db:\n    image: postgres:16\n"),
    ("serviço sem imagem vira vazio", "services:\n  app:\n    build: .\n"),
    ("serviço que não é mapa é ignorado", "services:\n  app: nginx\n  db:\n    image: redis\n"),
    ("sem services", "version: '3'\n"),
]
saida = [{"titulo": t, "entrada": e, "saida": recursos_app.service_images(e)} for t, e in CASOS]
Path(ROOT / "tests" / "fixtures" / "imagens_servico_casos.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
