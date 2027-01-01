"""Gera tests/fixtures/historico_deploy_casos.json com a saída de GET /api/history do Python.

Rodar na raiz: python3 tests/gerar_historico_deploy.py. Chama main.get_deploy_history() com o
clone (REPO_DIR) e o git (_run_git) falsos. A paridade com o Rust é testada em
backend-rs/src/historico_deploy.rs.
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402


def caso(titulo, *, existe=True, saida=None):
    """saida None: o git falhou (o Python levanta HTTPException e devolve lista vazia)."""
    chamadas = []

    def git(args, cwd=None):
        chamadas.append(args)
        if saida is None:
            raise HTTPException(status_code=500, detail="Erro Git: fatal")
        return saida.strip()  # _run_git devolve stdout.strip()

    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "clone"
        if existe:
            repo.mkdir()
        with mock.patch.object(main, "REPO_DIR", repo), mock.patch.object(main, "_run_git", git):
            resposta = main.get_deploy_history()
    if chamadas:
        assert chamadas == [["log", "-n", "15", "--pretty=format:%h|%cI|%s"]], chamadas
    # O git da imagem do Python emite UTC com Z no %cI; o do bookworm (Rust), +00:00.
    # O Rust normaliza +00:00 para Z, então a resposta esperada também normaliza.
    for item in resposta.get("history", []):
        if item["date"].endswith("+00:00"):
            item["date"] = item["date"][:-6] + "Z"
    return {"titulo": titulo, "existe": existe, "saida": saida, "resposta": resposta}


def gerar():
    return [
        caso("clone ausente", existe=False, saida="abc1234|2026-12-30T10:00:00-03:00|nunca lido"),
        caso("git falhou", saida=None),
        caso("saída vazia", saida=""),
        caso("dois commits", saida="abc1234|2026-12-30T10:00:00-03:00|segunda versão de teste\n"
                                   "def5678|2026-12-29T09:00:00-03:00|apps de teste\n"),
        caso("barra na mensagem fica na mensagem", saida="abc1234|2026-12-30T10:00:00+00:00|a|b|c"),
        caso("linha sem três partes é ignorada", saida="abc1234|2026-12-30T10:00:00+00:00\nsó texto\n"
                                                       "def5678|2026-12-29T09:00:00+00:00|ok"),
        caso("mensagem vazia", saida="abc1234|2026-12-30T10:00:00+00:00|"),
        caso("espaços nas pontas da saída", saida="  \n abc1234|2026-12-30T10:00:00+00:00|fim com espaço  \n\n"),
        caso("fim de linha CRLF", saida="abc1234|2026-12-30T10:00:00+00:00|um\r\ndef5678|2026-12-29T09:00:00+00:00|dois"),
        caso("separadores de linha do Python", saida="a1|d1|um a2|d2|dois\x0ca3|d3|três\x1ca4|d4|quatro\x85a5|d5|cinco"),
        caso("espaço no meio da linha fica", saida="a1|d1|  meio  \n\ta2|d2|tab"),
        caso("acentos e emoji", saida="a1|d1|Atualização do painel ✅"),
        caso("separador ASCII nas pontas", saida="\x1ca1|d1|x\x1f"),
    ]


if __name__ == "__main__":
    destino = ROOT / "tests" / "fixtures" / "historico_deploy_casos.json"
    destino.write_text(json.dumps(gerar(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"gravado: {destino}")
