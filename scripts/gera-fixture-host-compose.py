"""Gera tests/fixtures/host_compose_casos.json: o domínio do app pelo compose, com as funções REAIS do Python
(app_options.services, labels_of e app_address.host_of). Sem rede. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_options  # noqa: E402
import app_address  # noqa: E402

CASOS = [
    ("rótulos em mapa", "meuapp", "services:\n  meuapp:\n    image: x\n    labels:\n      traefik.http.routers.meuapp.rule: \"Host(`app.exemplo.com`)\"\n"),
    ("rótulos em lista", "meuapp", "services:\n  meuapp:\n    image: x\n    labels:\n      - \"traefik.enable=true\"\n      - \"traefik.http.routers.meuapp.rule=Host(`lista.exemplo.com`)\"\n"),
    ("duas rotas, vale a primeira", "meuapp", "services:\n  meuapp:\n    image: x\n    labels:\n      traefik.http.routers.a.rule: \"Host(`primeiro.exemplo.com`)\"\n      traefik.http.routers.b.rule: \"Host(`segundo.exemplo.com`)\"\n"),
    ("regra sem Host", "meuapp", "services:\n  meuapp:\n    image: x\n    labels:\n      traefik.http.routers.meuapp.rule: \"PathPrefix(`/x`)\"\n"),
    ("serviço sem rótulos", "meuapp", "services:\n  meuapp:\n    image: x\n"),
    ("serviço com outro nome", "meuapp", "services:\n  outro:\n    image: x\n    labels:\n      traefik.http.routers.outro.rule: \"Host(`outro.exemplo.com`)\"\n"),
]

casos = []
for titulo, nome, texto in CASOS:
    servico = app_options.services(texto).get(nome)
    host = app_address.host_of(app_options.labels_of(servico or {}))
    casos.append({"titulo": titulo, "nome": nome, "compose": texto, "resultado": host})

destino = RAIZ / "tests" / "fixtures" / "host_compose_casos.json"
destino.write_text(json.dumps({"casos": casos}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado", destino, len(casos), "casos")
for c in casos:
    print(" ", c["titulo"], "->", repr(c["resultado"]))
