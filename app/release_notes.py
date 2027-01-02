"""Notas de versão do próprio VerticeLab: a versão instalada, as anteriores e a próxima em preparo.

Fontes públicas, sem token: o CHANGELOG.md do repositório (texto principal) e as releases publicadas
no GitHub (data, link e texto quando não há seção no CHANGELOG). A resposta guarda só versões e textos,
nada de servidor, IP ou domínio. Leitura feita de tempos em tempos e guardada em memória por uma hora.
"""

from __future__ import annotations
import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

from version import VERSION

REPO = os.getenv("VERTICELAB_REPO_ATUALIZACAO", "ao-jeferson/VerticeLab")
CHANGELOG_URL = f"https://raw.githubusercontent.com/{REPO}/main/CHANGELOG.md"
RELEASES_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
TTL = 3600
HEADER = re.compile(r"^## (?:(v\d+\.\d+\.\d+)(?:\s+—\s+(.*))?|(Não lançado))\s*$")
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
LIMIT = 200_000

_lock = threading.Lock()
_cache: dict = {"em": 0.0, "dados": None}


def _get(url: str) -> bytes:
    pedido = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "VerticeLab"})
    with urllib.request.urlopen(pedido, timeout=15) as resposta:
        return resposta.read(LIMIT)


def _key(tag: str) -> tuple[int, int, int]:
    found = TAG.match(tag or "")
    return tuple(int(p) for p in found.groups()) if found else (0, 0, 0)  # type: ignore[return-value]


def sections(changelog: str) -> list[dict]:
    """Divide o CHANGELOG em seções: a próxima versão (sem número) e cada versão publicada."""
    found: list[dict] = []
    current = None
    for line in changelog.splitlines():
        head = HEADER.match(line)
        if head:
            if head.group(3):
                current = {"versao": "", "tag": "", "titulo": "Próxima versão", "data": "", "texto": [], "proxima": True}
            else:
                current = {"versao": head.group(1)[1:], "tag": head.group(1), "titulo": (head.group(2) or "").strip(),
                           "data": "", "texto": [], "proxima": False}
            found.append(current)
        elif current is not None:
            current["texto"].append(line)
    for item in found:
        item["texto"] = "\n".join(item["texto"]).strip()
    return found


def releases(lista: list[dict]) -> dict[str, dict]:
    out = {}
    for item in lista:
        tag = item.get("tag_name") or ""
        if TAG.match(tag) and not item.get("draft"):
            out[tag] = {"data": item.get("published_at") or "", "link": item.get("html_url") or "",
                        "texto": (item.get("body") or "").strip()}
    return out


def _fetch() -> tuple[list[dict], dict[str, dict], list[str]]:
    """Lê o CHANGELOG e as releases. Falhas viram mensagens, sem derrubar a resposta."""
    erros = []
    secoes: list[dict] = []
    try:
        secoes = sections(_get(CHANGELOG_URL).decode("utf-8", "replace"))
    except (OSError, ValueError):
        # Texto fixo, igual ao Rust: a mensagem da biblioteca difere entre os lados.
        erros.append("não consegui ler o CHANGELOG")
    publicadas: dict[str, dict] = {}
    try:
        publicadas = releases(json.loads(_get(RELEASES_URL)))
    except (OSError, ValueError):
        erros.append("não consegui ler as releases do GitHub")
    return secoes, publicadas, erros


def montar(secoes: list[dict], publicadas: dict[str, dict], erros: list[str], versao: str = VERSION) -> dict:
    """Junta CHANGELOG e releases numa resposta só. Pura: não lê rede."""
    versoes: list[dict] = []
    vistas = set()
    for item in secoes:
        if item["proxima"]:
            versoes.append({**item, "link": ""})
            continue
        rel = publicadas.get(item["tag"], {})
        vistas.add(item["tag"])
        versoes.append({**item, "data": rel.get("data", ""), "link": rel.get("link", ""),
                        "texto": item["texto"] or rel.get("texto", "")})
    for tag, rel in publicadas.items():
        if tag not in vistas:
            versoes.append({"versao": tag[1:], "tag": tag, "titulo": "", "data": rel["data"], "link": rel["link"],
                            "texto": rel["texto"], "proxima": False})

    versoes = [v for v in versoes if v["proxima"] or v["texto"]]
    versoes.sort(key=lambda v: (not v["proxima"], tuple(-x for x in _key(v["tag"]))))
    instalada = f"v{versao}"
    for v in versoes:
        v["instalada"] = v["tag"] == instalada and not v["proxima"]
    return {"versao": versao, "versoes": versoes, "erro": "; ".join(erros)}


def _build() -> dict:
    secoes, publicadas, erros = _fetch()
    # VERSION lido na hora: o default de montar() fica preso ao valor do import.
    return montar(secoes, publicadas, erros, VERSION)


def _cache_file() -> Path:
    # Compartilhado com o Rust no volume de dados: quem lê primeiro guarda
    # por uma hora e os dois lados devolvem o mesmo texto. [R3]
    return Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "release-notes-cache.json"


def view() -> dict:
    with _lock:
        try:
            guardado = json.loads(_cache_file().read_text(encoding="utf-8"))
            if time.time() - guardado["em"] <= TTL:
                return guardado["dados"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if _cache["dados"] is None or time.time() - _cache["em"] > TTL:
            _cache["dados"] = _build()
            _cache["em"] = time.time()
            try:
                arquivo = _cache_file()
                arquivo.parent.mkdir(parents=True, exist_ok=True)
                tmp = arquivo.with_suffix(".tmp")
                tmp.write_text(json.dumps({"em": _cache["em"], "dados": _cache["dados"]}), encoding="utf-8")
                tmp.replace(arquivo)
            except OSError:
                pass
        return _cache["dados"]
