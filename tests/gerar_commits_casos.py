"""Gera tests/fixtures/commits_app_casos.json com a saída de app/main.py parse_commits().

Rodar na raiz: python3 tests/gerar_commits_casos.py. A paridade com o Rust é testada em
backend-rs/src/commits_app.rs. Só a leitura da saída do git log; o git em si fica de fora.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import git_log  # noqa: E402

casos = [
    ("vazio", ""),
    ("um commit", "a1b2c3d|2026-12-30T10:00:00-03:00|Jeferson|feat(app): nova versão"),
    ("três commits com barra no assunto",
     "a1|2026-12-30T10:00:00-03:00|A|fix: a|b\n"
     "b2|2026-12-29T09:00:00-03:00|B|chore: troca de porta\n"
     "c3|2026-12-28T08:00:00-03:00|C|docs: ok"),
    ("linha fora do formato é ignorada", "linha sem barras\nx|y|z|w"),
    ("linha com 3 partes é ignorada", "a|b|c\nd|e|f|g"),
]
saida = [{"titulo": t, "entrada": e, "saida": git_log.parse_commits(e)} for t, e in casos]
destino = ROOT / "tests" / "fixtures" / "commits_app_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
