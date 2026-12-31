"""Gera tests/fixtures/compose_check_casos.json: compose_check.check sem o Docker Compose,
incluindo YAML inválido e chave repetida, cuja mensagem do PyYAML o Rust traduz ([R9])."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import compose_check  # noqa: E402

compose_check._compose_error = lambda texto: ""  # o Docker Compose fica de fora deste porte

CASOS = [
    ("meuapp", "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x\n"),
    ("meuapp", "services:\n  outro:\n    image: x\n"),
    ("meuapp", "services:\n  meuapp:\n    container_name: meuapp\n"),
    ("meuapp", "services:\n  meuapp:\n  outro:\n    image: x\n    container_name: meuapp\n"),
    ("meuapp", "services: {}\n"),
    ("meuapp", "sem_servicos: 1\n"),
    ("meuapp", "services:\n  meuapp: 3\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n    volumes:\n      - ./dados:/var/lib/app\n      - /srv/x:/dados:ro\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n    volumes:\n      - /srv/x:/dados\n      - /srv/y:/y\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n    volumes:\n      - dados:/dados\nvolumes:\n  dados: {}\n"),
    # YAML inválido: a mensagem e a linha são as do PyYAML (_syntax), traduzidas no Rust.
    ("meuapp", "services: ["),
    ("meuapp", "services:\n\tmeuapp:\n    image: x\n"),
    ("meuapp", "services:\n  meuapp\n    image: x\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x\n   container_name: meuapp\n"),
    ("meuapp", "services:\n  meuapp:\n    image: \"x\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x: y\n"),
    ("meuapp", "services:\n - meuapp\n  image: x\n"),
    ("meuapp", "services: {meuapp: {image: x, container_name: meuapp}\n"),
    ("meuapp", "services:\n  meuapp:\n    image: *ref\n"),
    ("meuapp", "services:\n  meuapp:\n    image: !!foo bar\n"),
    ("meuapp", "services:\n  meuapp:\n    image: !minhatag bar\n"),
    ("meuapp", ":\n"),
    ("meuapp", "a: [1, 2\nb: 3\n"),
    ("meuapp", "a: [1,,2]\n"),
    ("meuapp", "a: 1\n- b\n"),
    ("meuapp", "- a\nb: 1\n"),
    ("meuapp", "a: b\nc\n"),
    ("meuapp", "a: @foo\n"),
    ("meuapp", "a: \"\\q\"\n"),
    ("meuapp", "a: *\n"),
    ("meuapp", "%YAML 9.9\n---\na: 1\n"),
    ("meuapp", "a: 1\n---\nb: 2\n"),
    # Chave repetida no mesmo mapa: o PyYAML recusa, o serde aceitaria.
    ("meuapp", "services:\n  meuapp:\n    image: x\n    image: y\n    container_name: meuapp\n"),
    ("meuapp", "a: 1\na: 2\n"),
    ("meuapp", "a: {b: 1, b: 2}\n"),
    ("meuapp", "services:\n  meuapp:\n    image: x\n  meuapp:\n    image: y\n"),
    # Mesma chave em mapas diferentes é normal.
    ("meuapp", "services:\n  meuapp:\n    image: x\n    container_name: meuapp\n  outro:\n    image: y\n    container_name: outro\n"),
]
saida = []
for app, texto in CASOS:
    r = compose_check.check(texto, app)
    saida.append({"app": app, "entrada": texto, "esperado": r})
Path(__file__).parent.joinpath("fixtures", "compose_check_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
