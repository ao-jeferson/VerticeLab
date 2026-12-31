"""Gera tests/fixtures/volumes_app_casos.json com a saída de app/recursos_app.py volumes_do_app().

Rodar na raiz: python3 tests/gerar_volumes_app_casos.py. A paridade com o Rust é testada em
backend-rs/src/recursos_app.rs. Só a regra do catálogo, sem Docker.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import recursos_app  # noqa: E402

CASOS = [
    ("app curado com volumes", {"origin": "curado", "volumes": ["/data", "/config"]}),
    ("app curado sem volumes", {"origin": "curado"}),
    ("app de outra origem", {"origin": "comunidade", "volumes": ["/data"]}),
    ("app fora do catálogo", None),
    ("catálogo vazio", {}),
]
saida = [{"titulo": t, "entrada": e, "saida": recursos_app.volumes_do_app(e)} for t, e in CASOS]
destino = ROOT / "tests" / "fixtures" / "volumes_app_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
