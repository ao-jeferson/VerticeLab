"""Gera tests/fixtures/apps_casos.json com a saída do Python para /api/apps (list_apps).

Rodar na raiz: python3 tests/gerar_apps_casos.py. A lista de containers vem de tests/fixtures/containers_casos.json
(a saída já conferida de _build_containers) e as pastas de stacks são falsas. A paridade com o Rust é testada em
backend-rs/src/containers_view.rs.
"""
import json
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402

STACKS = ["nextcloud", "bkp-task", "sem-container"]


def gerar():
    containers = json.loads((ROOT / "tests/fixtures/containers_casos.json").read_text(encoding="utf-8"))["saida"]

    def cache(chave, _ttl, _fn):
        return {"containers": containers} if chave == "containers" else {"nomes": STACKS}

    with mock.patch.object(main, "_cached_sync", side_effect=cache):
        apps = main.list_apps()["apps"]
    return {"stacks": STACKS, "containers": containers, "saida": apps}


if __name__ == "__main__":
    out = ROOT / "tests" / "fixtures" / "apps_casos.json"
    out.write_text(json.dumps(gerar(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"gravado {out}")
