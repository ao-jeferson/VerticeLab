"""Gera tests/fixtures/atividade_app_casos.json com a saída de History.activity() de app/history.py.

Rodar na raiz: python3 tests/gerar_atividade_casos.py. A paridade com o Rust é testada em
backend-rs/src/atividade_app.rs. Usa um history.db temporário, sem Docker.
"""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import history  # noqa: E402

LINHAS = [
    (1700000000, "publicar", "publicar meuapp (admin)"),
    (1700000100, "login", "admin entrou"),
    (1700000200, "publicar", "publicar outro (admin)"),
    (1700000300, "container", "MeuApp reiniciado"),
    (1700000400, "publicar", "publicar meuapp (comum)"),
    (1700000500, "usuários", "criado comum"),
]
CASOS = [
    ("sem filtro, limite 10", dict(limit=10)),
    ("busca por nome, limite 10", dict(limit=10, search="meuapp")),
    ("último publicar do app", dict(limit=1, search="publicar meuapp ", action="publicar")),
    ("oculta ações de administrador", dict(limit=10, hide=("login", "usuários"))),
    ("só uma ação", dict(limit=10, action="publicar")),
    ("limite zero traz todos", dict(limit=0)),
]

casos = []
with tempfile.TemporaryDirectory() as tmp:
    caminho = Path(tmp) / "history.db"
    h = history.History(caminho)
    con = sqlite3.connect(caminho)
    con.executemany("INSERT INTO activity (ts, action, detail) VALUES (?, ?, ?)", LINHAS)
    con.commit()
    con.close()
    for titulo, args in CASOS:
        saida = h.activity(**args)
        entrada = {k: (list(v) if isinstance(v, tuple) else v) for k, v in args.items()}
        casos.append({"titulo": titulo, "linhas": [list(x) for x in LINHAS], "entrada": entrada, "saida": saida})

destino = ROOT / "tests" / "fixtures" / "atividade_app_casos.json"
destino.write_text(json.dumps(casos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(casos), "casos")
