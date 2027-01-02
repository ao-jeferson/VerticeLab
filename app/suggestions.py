"""Sugestões da Loja: sorteio sobre o catálogo que já está em memória, sem rede nem disco."""
from __future__ import annotations
import random


def pick_suggestions(catalog: list[dict], installed_names: set[str], count: int) -> list[dict]:
    """Só entram apps com descrição: são os conferidos à mão no verticelab-catalogo, com imagem e porta certas."""
    pool = [
        a for a in catalog
        if a.get("description") and a.get("suggest", True) and not any(a["id"] in name for name in installed_names)
    ]
    return random.sample(pool, min(count, len(pool)))
