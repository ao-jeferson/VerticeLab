"""Gera tests/fixtures/erro_git_casos.json com app/git_log.py erro_git(), a formatação de _run_git.

Rodar na raiz: python3 tests/gerar_git_casos.py. Paridade no Rust: backend-rs/src/clone_apps.rs.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import git_log  # noqa: E402

CASOS = [
    "fatal: not a git repository (or any of the parent directories): .git\n",
    "fatal: unable to access 'https://x-access-token:ghp_segredo@github.com/a/b.git/': erro\n",
    "  fatal: ambiguous argument   \n",
    "",
]
saida = [{"titulo": f"stderr {i}", "entrada": e, "saida": git_log.erro_git(e)} for i, e in enumerate(CASOS, 1)]
Path(ROOT / "tests" / "fixtures" / "erro_git_casos.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
