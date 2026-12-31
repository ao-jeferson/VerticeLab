"""Gera tests/fixtures/aviso_dados_casos.json com app/recursos_app.py data_warning().

Rodar na raiz: python3 tests/gerar_aviso_dados_casos.py. Paridade no Rust: backend-rs/src/dados_risco.rs.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import recursos_app  # noqa: E402

COMPOSE_SEM_PASTA = "services:\n  meuapp:\n    image: nginx\n"
COMPOSE_COM_PASTA = "services:\n  meuapp:\n    image: nginx\n    volumes:\n      - /srv/stacks/meuapp/data:/data\n"
CASOS = [
    ("sem compose", None, ["/data"], None),
    ("pasta só no container", "meuapp", ["/data", "/cache/x"], COMPOSE_SEM_PASTA),
    ("pasta já montada não avisa", "meuapp", ["/data"], COMPOSE_COM_PASTA),
    ("nome com ponto e barra", "meuapp", ["/var/lib/.dados/"], COMPOSE_SEM_PASTA),
    ("nomes iguais ganham o caminho completo", "meuapp", ["/a/data", "/b/data"], COMPOSE_SEM_PASTA),
]
saida = []
for titulo, app, pastas, compose in CASOS:
    saida.append({"titulo": titulo, "app": app, "pastas": pastas, "compose": compose,
                  "saida": recursos_app.data_warning(app or "", pastas, compose)})
Path(ROOT / "tests" / "fixtures" / "aviso_dados_casos.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
