"""Partes de uma referência de imagem, como ghcr.io/dono/app:1.2@sha256:…"""


from __future__ import annotations
def parse(ref: str) -> dict:
    """Partes de uma referência. name é o que vem antes da tag, como está escrito no compose."""
    name, _, digest = ref.partition("@")
    tag = ""
    if ":" in name.rsplit("/", 1)[-1]:
        name, tag = name.rsplit(":", 1)
    host, _, path = name.partition("/")
    if not path or not ("." in host or ":" in host or host == "localhost"):
        host, path = "docker.io", name
    if host in ("docker.io", "index.docker.io"):
        host, path = "docker.io", path if "/" in path else f"library/{path}"
    return {"name": name, "host": host, "path": path, "tag": tag or "latest", "digest": digest}


def same_image(a: str, b: str) -> bool:
    x, y = parse(a), parse(b)
    return (x["host"], x["path"]) == (y["host"], y["path"])


def same_tag(a: str, b: str) -> bool:
    return same_image(a, b) and parse(a)["tag"] == parse(b)["tag"]
