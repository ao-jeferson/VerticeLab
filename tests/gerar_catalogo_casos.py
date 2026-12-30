"""Gera tests/fixtures/catalogo_casos.json com a resposta do Python para /api/catalog e /api/catalog/{id}.

Rodar na raiz: python3 tests/gerar_catalogo_casos.py. Docker é trocado por lista vazia, para o resultado não
depender da máquina. A paridade com o Rust é testada em backend-rs/src/catalog.rs.
"""
import json
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402

CASES_LIST = [
    {}, {"q": "nextcloud"}, {"q": "NextCloud"}, {"q": "zzz-nao-existe"},
    {"category": "Mídia"}, {"per_page": "10", "page": "2"}, {"per_page": "0"},
    {"sort": "az", "per_page": "5"}, {"sort": "za", "per_page": "5"},
    {"q": "a", "per_page": "7", "page": "3"},
]


def main_list(params):
    kwargs = {"q": "", "category": "", "page": 1, "per_page": 24, "sort": ""}
    for k, v in params.items():
        kwargs[k] = int(v) if k in ("page", "per_page") else v
    return main.get_catalog(**kwargs)


def main_detail(app_id):
    try:
        return {"status": 200, "body": main.get_catalog_app(app_id)}
    except main.HTTPException as exc:
        return {"status": exc.status_code, "body": {"detail": exc.detail}}




if __name__ == "__main__":
    with mock.patch.object(main, "_installed_container_names", return_value=set()), \
         mock.patch.object(main, "_has_authelia", return_value=False), \
         mock.patch.object(main, "DOMAIN", ""):
        listas = [{"params": p, "resposta": main_list(p)} for p in CASES_LIST]
        ids = [a["id"] for a in main.CATALOG_CACHE[:3]]
        detalhes = [{"id": i, "resposta": main_detail(i)} for i in ids + ["nao-existe-xyz"]]
        ruim = main_detail("Nao_Valido!")
    with mock.patch.object(main, "_installed_container_names", return_value=set()), \
         mock.patch.object(main, "_has_authelia", return_value=True), \
         mock.patch.object(main, "DOMAIN", "exemplo.test"):
        com_dominio = main_list({"per_page": "3"})
    saida = {
        "lista": listas,
        "detalhe": detalhes,
        "detalhe_id_invalido": ruim,
        "lista_com_dominio": com_dominio,
    }
    out = ROOT / "tests" / "fixtures" / "catalogo_casos.json"
    out.write_text(json.dumps(saida, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    print(f"gravado {out} ({len(listas)} listas, {len(detalhes)} detalhes)")
