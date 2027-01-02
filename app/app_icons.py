"""Ícone de cada container: o id do app no catálogo, que é o nome do ícone no selfh.st.

O nome da imagem sozinho erra muito: adguard/adguardhome é adguard-home, jgraph/drawio é draw-io.
"""
from __future__ import annotations
# Imagens de apoio cujo nome não é o do catálogo.
ALIASES = {"postgres": "postgresql", "mongo": "mongodb", "cloudflared": "cloudflare"}


def _repo(image: str) -> str:
    """Imagem sem versão nem registro padrão: docker.io/library/redis:7 vira redis."""
    ref = image.split("@")[0].lower()
    head, _, last = ref.rpartition("/")
    ref = f"{head}/{last.split(':')[0]}" if head else last.split(":")[0]
    return ref.removeprefix("docker.io/").removeprefix("library/")


def by_image(details: dict) -> dict[str, str]:
    """Imagem -> id, a partir dos apps conferidos do catálogo."""
    return {_repo(d["image"]): app_id for app_id, d in details.items() if d.get("image")}


def icon_id(name: str, image: str, ids: set[str], known: dict[str, str]) -> str:
    """O app publicado pela Loja tem o id como nome do container. Depois vale a imagem."""
    if name.lower() in ids:
        return name.lower()
    repo = _repo(image)
    base = repo.rsplit("/", 1)[-1]
    if repo in known:
        return known[repo]
    guess = ALIASES.get(base, base)
    # komodo-core e immich-server: tira o fim até achar um app do catálogo.
    while guess not in ids and "-" in guess:
        guess = guess.rsplit("-", 1)[0]
    return guess if guess in ids else base or "docker"
