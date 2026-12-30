#!/usr/bin/env python3
"""Gera docs/API.en.md e docs/API.pt-BR.md a partir do contrato OpenAPI.

A fonte é docs/api-contrato.json, o mesmo esquema que o Swagger em
/api/docs mostra, enriquecido por app/api_docs.py. Rode depois de mudar a
API; o teste tests/test_api_docs.py reprova se os arquivos ficarem velhos.
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import api_docs  # noqa: E402

TEXTOS = {
    "en": {
        "arquivo": "API.en.md",
        "titulo": "# VerticeLab API reference",
        "intro": (
            "Every route of the panel API, generated from the OpenAPI contract "
            "(`docs/api-contrato.json`). The interactive Swagger, with request and "
            "response schemas, lives at `/api/docs` on your own panel, behind the "
            "admin session; the raw schema is at `/api/openapi.json`.\n\n"
            "Sign in through the panel first: `/api/` routes need the `vl_session` "
            "cookie, and administration routes need an admin account (401 without a "
            "session, 403 for a regular account). The Backend column shows who "
            "answers each route today, because the panel is migrating from Python "
            "to Rust route by route, each one released only with proven HTTP parity "
            "(`scripts/paridade-http.py`).\n\n"
            "Portuguese version: [API.pt-BR.md](API.pt-BR.md)."
        ),
        "grupo": "## {nome}",
        "cabecalho": "| Method | Route | Summary | Backend today |",
        "backend": {
            "liberadas": "Rust (parity proven)",
            "pendentes": "Python (Rust port pending parity)",
            "soNoRust": "Rust only",
            "sonda": "Rust (health probe)",
            "python": "Python",
        },
    },
    "pt": {
        "arquivo": "API.pt-BR.md",
        "titulo": "# Referência da API do VerticeLab",
        "intro": (
            "Todas as rotas da API do painel, geradas do contrato OpenAPI "
            "(`docs/api-contrato.json`). O Swagger interativo, com esquemas de "
            "entrada e saída, fica em `/api/docs` no seu próprio painel, atrás da "
            "sessão de administrador; o esquema cru fica em `/api/openapi.json`.\n\n"
            "Entre pelo painel antes: rotas `/api/` exigem o cookie `vl_session`, e "
            "rotas de administração exigem conta de administrador (401 sem sessão, "
            "403 para conta comum). A coluna Backend mostra quem responde cada rota "
            "hoje, porque o painel está migrando de Python para Rust rota a rota, "
            "cada uma liberada só com paridade HTTP provada "
            "(`scripts/paridade-http.py`).\n\n"
            "Versão em inglês: [API.en.md](API.en.md)."
        ),
        "grupo": "## {nome}",
        "cabecalho": "| Método | Rota | Resumo | Backend hoje |",
        "backend": {
            "liberadas": "Rust (paridade provada)",
            "pendentes": "Python (porte Rust aguardando paridade)",
            "soNoRust": "só Rust",
            "sonda": "Rust (sonda de saúde)",
            "python": "Python",
        },
    },
}


def gera(esquema: dict, idioma: str) -> str:
    t = TEXTOS[idioma]
    linhas = [t["titulo"], "", t["intro"], ""]
    grupos = {}
    for caminho, item in esquema.get("paths", {}).items():
        for metodo, operacao in item.items():
            if metodo.lower() not in api_docs.VERBOS:
                continue
            grupo = (operacao.get("tags") or ["panel"])[0]
            grupos.setdefault(grupo, []).append((caminho, metodo.upper(), operacao))
    descricoes = {tag["name"]: tag.get("description", "") for tag in esquema.get("tags", [])}
    for grupo in sorted(grupos):
        nome = descricoes.get(grupo, grupo)
        linhas += [t["grupo"].format(nome=nome), "", t["cabecalho"], "|---|---|---|---|"]
        for caminho, metodo, operacao in sorted(grupos[grupo]):
            resumo = (operacao.get("summary") or "").replace("|", "\\|")
            backend = t["backend"][operacao.get("x-verticelab-backend", "python")]
            linhas.append(f"| {metodo} | `{caminho}` | {resumo} | {backend} |")
        linhas.append("")
    return "\n".join(linhas).rstrip() + "\n"


def main():
    contrato = json.loads((RAIZ / "docs" / "api-contrato.json").read_text(encoding="utf-8"))
    versao = contrato.get("info", {}).get("version", "")
    esquema = api_docs.enriquece(contrato, versao)
    for idioma, t in TEXTOS.items():
        destino = RAIZ / "docs" / t["arquivo"]
        destino.write_text(gera(esquema, idioma), encoding="utf-8")
        print(destino)


if __name__ == "__main__":
    main()
