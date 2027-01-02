"""Quem pode chamar cada rota da API.

Regra: administrador pode tudo; usuário comum, só o que está em USER_ROUTES. Uma rota nova nasce
fechada para ele. Para abrir, acrescente em access_rules.json e confira que a resposta não traz segredo.
As rotas sem login ficam em public_paths.

A fonte é app/access_rules.json, lido também pelo Rust (backend-rs/src/access.rs). Assim as duas
versões não divergem enquanto convivem.
"""
from __future__ import annotations
import json
import re
from pathlib import Path

RULES = json.loads((Path(__file__).resolve().parent / "access_rules.json").read_text(encoding="utf-8"))

PUBLIC_PATHS = set(RULES["public_paths"])
PASSWORD_CHANGE_PATHS = set(RULES["password_change_paths"])
USER_ROUTES = {method: tuple(paths) for method, paths in RULES["user_routes"].items()}

_ALLOWED = {
    method: re.compile("|".join(re.escape(p).replace(r"\{\}", "[^/]+") for p in paths))
    for method, paths in USER_ROUTES.items()
}


def user_allowed(method: str, path: str) -> bool:
    """path é o do scope da requisição, o mesmo que escolhe a rota."""
    rule = _ALLOWED.get(method)
    return bool(rule and rule.fullmatch(path))
