#!/usr/bin/env python3
"""Gera o site público do VerticeLab (GitHub Pages) a partir do CHANGELOG.md.

Saída em _site/: index.html (página do produto, com a última versão) e
versoes.html (todas as notas de versão). Sem dependências além da biblioteca
padrão. Não lê nem grava IP, domínio ou dado de servidor.

Uso: python3 scripts/gerar-site.py [saida]
"""
import html
import os
import re
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELO = os.path.join(RAIZ, "site", "modelo", "index.html")
CHANGELOG = os.path.join(RAIZ, "CHANGELOG.md")
SAIDA = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, "_site")


def inline(texto):
    """Escapa HTML e aplica negrito e código de uma linha."""
    t = html.escape(texto, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return t


def ler_versoes():
    """Devolve [(titulo, data, [linhas])], na ordem do arquivo.

    Seções "## vX.Y.Z — dd/mm/aaaa" viram versões. "## Não lançado" vira
    "Próxima versão", sem data.
    """
    versoes = []
    atual = None
    with open(CHANGELOG, encoding="utf-8") as f:
        for linha in f:
            linha = linha.rstrip("\n")
            if linha.startswith("## "):
                cab = linha[3:].strip()
                if cab.lower().startswith("não lançado"):
                    atual = {"titulo": "Próxima versão", "data": "", "linhas": []}
                else:
                    m = re.match(r"(v[\d.]+[\w.-]*)\s*—\s*(.*)", cab)
                    if not m:
                        atual = None
                        continue
                    atual = {"titulo": m.group(1), "data": m.group(2), "linhas": []}
                versoes.append(atual)
            elif atual is not None:
                atual["linhas"].append(linha)
    return versoes


def resumo_da_versao(linhas):
    """Primeiro parágrafo de texto (sem títulos nem listas) da versão."""
    for linha in linhas:
        s = linha.strip()
        if s and not s.startswith(("#", "-", "*", "|", ">")):
            return s
    return ""


def para_html(linhas):
    """Converte as linhas de uma versão em HTML simples."""
    saida = []
    aberta = None  # "ul" ou "p"
    for linha in linhas:
        s = linha.rstrip()
        if not s.strip():
            if aberta:
                saida.append(f"</{aberta}>")
                aberta = None
            continue
        if s.startswith("### "):
            if aberta:
                saida.append(f"</{aberta}>")
                aberta = None
            saida.append(f"<h4>{inline(s[4:])}</h4>")
        elif s.lstrip().startswith("- "):
            if aberta != "ul":
                if aberta:
                    saida.append(f"</{aberta}>")
                saida.append("<ul>")
                aberta = "ul"
            saida.append(f"<li>{inline(s.lstrip()[2:])}</li>")
        else:
            if aberta != "p":
                if aberta:
                    saida.append(f"</{aberta}>")
                saida.append("<p>")
                aberta = "p"
            saida.append(inline(s.strip()) + " ")
    if aberta:
        saida.append(f"</{aberta}>")
    return "\n".join(saida)


def pagina_versoes(versoes, modelo):
    blocos = []
    for v in versoes:
        data = f' <span class="data">{html.escape(v["data"])}</span>' if v["data"] else ""
        blocos.append(
            f'<section class="versao"><h2>{html.escape(v["titulo"])}{data}</h2>\n'
            f'{para_html(v["linhas"])}</section>'
        )
    corpo = "\n".join(blocos) or "<p>Ainda não há versões publicadas.</p>"
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Notas de versão | VerticeLab</title>
<meta name="description" content="Todas as versões do VerticeLab, com as novidades de cada uma.">
<link rel="stylesheet" href="estilo.css">
</head>
<body class="notas">
<header class="top"><div class="wrap">
  <a class="brand" href="index.html">Vertice<span>Lab</span></a>
  <nav aria-label="Principal"><ul><li><a href="index.html">Início</a></li><li><a href="https://github.com/ao-jeferson/VerticeLab/releases">Releases no GitHub</a></li></ul></nav>
</div></header>
<main class="wrap">
<h1>Notas de versão</h1>
<p class="sub">Gerado automaticamente a partir do CHANGELOG do repositório, a cada release.</p>
{corpo}
</main>
<footer><div class="wrap"><a href="index.html">VerticeLab</a> · Produto open source da <a href="https://www.hadestech.com.br">HadesTech</a> · <a href="https://www.hadestech.com.br/verticelab">hadestech.com.br/verticelab</a> · Licença AGPL-3.0</div></footer>
</body>
</html>
"""


def bloco_ultima_versao(versoes):
    publicadas = [v for v in versoes if v["titulo"] != "Próxima versão"]
    if not publicadas:
        return ""
    v = publicadas[0]
    resumo = html.escape(resumo_da_versao(v["linhas"]))
    return (
        '<div class="ultima-versao">'
        f'<strong>Versão atual: {html.escape(v["titulo"])}</strong>'
        f' <span>{html.escape(v["data"])}</span>'
        f'<p>{resumo}</p>'
        '<a href="versoes.html">Ver todas as novidades</a>'
        "</div>"
    )


def main():
    with open(MODELO, encoding="utf-8") as f:
        modelo = f.read()
    versoes = ler_versoes()
    pagina = modelo.replace("<!--ULTIMA_VERSAO-->", bloco_ultima_versao(versoes))
    os.makedirs(SAIDA, exist_ok=True)
    with open(os.path.join(SAIDA, "index.html"), "w", encoding="utf-8") as f:
        f.write(pagina)
    with open(os.path.join(SAIDA, "versoes.html"), "w", encoding="utf-8") as f:
        f.write(pagina_versoes(versoes, modelo))
    # Estilo do modelo, reaproveitado pelas notas de versão.
    estilo = re.search(r"<style>(.*?)</style>", modelo, re.S).group(1)
    extra = """
  .ultima-versao { margin-top: 24px; background: var(--card); border: 1px solid var(--line); border-radius: var(--radius); padding: 18px 22px; max-width: 720px; }
  .ultima-versao p { color: var(--muted); margin: 8px 0; }
  .ultima-versao a { color: var(--accent-2); }
  .notas main { padding-top: 40px; padding-bottom: 40px; }
  .notas h1 { font-size: 2.2rem; margin: 0 0 8px; }
  .notas .sub { color: var(--muted); margin: 0 0 32px; }
  .versao { border-top: 1px solid var(--line); padding: 24px 0; }
  .versao h2 { font-size: 1.4rem; margin: 0 0 12px; }
  .versao .data { color: var(--muted); font-size: .95rem; font-weight: 400; margin-left: 8px; }
  .versao h4 { margin: 18px 0 6px; font-size: 1rem; }
  .versao ul { padding-left: 20px; color: var(--muted); }
  .versao li { margin: 6px 0; }
  .versao p { color: var(--muted); }
  .notas code { background: var(--bg-2); padding: 1px 5px; border-radius: 4px; }
  .notas footer { padding: 24px 0; }
"""
    with open(os.path.join(SAIDA, "estilo.css"), "w", encoding="utf-8") as f:
        f.write(estilo + extra)
    # A página inicial também usa o CSS externo, para não repetir o estilo.
    with open(os.path.join(SAIDA, "index.html"), "w", encoding="utf-8") as f:
        f.write(re.sub(r"<style>.*?</style>", '<link rel="stylesheet" href="estilo.css">', pagina, flags=re.S)
                + "")
    print(f"Site gerado em {SAIDA} com {len(versoes)} seções de versão.")


if __name__ == "__main__":
    main()
