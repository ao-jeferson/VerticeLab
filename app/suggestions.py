"""Sugestões da Loja: sorteio sobre o catálogo que já está em memória, sem rede nem disco."""
import random


def is_self_hosted(category) -> bool:
    """O índice selfh.st também traz ícones de marcas ("Other"), que não são containers."""
    return "Self-Hosted" in str(category or "")


def pick_suggestions(catalog: list[dict], installed_names: set[str], count: int) -> list[dict]:
    pool = [
        a for a in catalog
        if a.get("self_hosted") and not any(a["id"] in name for name in installed_names)
    ]
    return random.sample(pool, min(count, len(pool)))
