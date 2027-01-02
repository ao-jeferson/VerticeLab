"""Lê e troca a imagem de cada serviço no docker-compose.yml, sem mexer no resto do texto."""

from __future__ import annotations
import yaml


def read(text: str) -> dict[str, str]:
    services = (yaml.safe_load(text) or {}).get("services") or {}
    return {name: str(s["image"]) for name, s in services.items() if isinstance(s, dict) and s.get("image")}


def _child(node, key: str):
    if isinstance(node, yaml.MappingNode):
        return next((value for name, value in node.value if name.value == key), None)
    return None


def replace(text: str, images: dict[str, str]) -> str:
    """Texto com as imagens novas. Comentários e ordem ficam como estavam. ValueError se não der para trocar só elas."""
    expected = {**read(text), **images}
    services = _child(yaml.compose(text, Loader=yaml.SafeLoader), "services")
    spans = {}
    for name, image in images.items():
        node = _child(_child(services, name), "image")
        if not isinstance(node, yaml.ScalarNode):
            raise ValueError(f"não foi possível achar a imagem de {name} no compose")
        spans[node.start_mark.index, node.end_mark.index] = image
    for (start, end), image in sorted(spans.items(), reverse=True):
        text = text[:start] + image + text[end:]
    # Um trecho reaproveitado com âncora trocaria também a imagem de outro serviço.
    try:
        same = read(text) == expected
    except yaml.YAMLError:
        same = False
    if not same:
        raise ValueError("o compose reaproveita a mesma linha de imagem em mais de um serviço")
    return text
