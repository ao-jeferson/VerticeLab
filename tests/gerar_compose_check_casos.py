"""Gera tests/fixtures/compose_check_casos.json: regras estruturais de compose_check.check (sem o Docker Compose).
Casos com YAML inválido ou chave repetida ficam fora: a mensagem de erro do YAML é do PyYAML e não é portada ainda."""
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
]
saida = []
for app, texto in CASOS:
    r = compose_check.check(texto, app)
    saida.append({"app": app, "entrada": texto, "esperado": r})
Path(__file__).parent.joinpath("fixtures", "compose_check_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
