"""Gera tests/fixtures/dados_pastas_casos.json chamando as funções reais de app/main.py e app/app_data.py.
Só as entradas são trocadas: _known_app (catálogo), REPO_DIR (composes) e host_disks.install_volumes (volumes).
Erro vira None (o Python levanta HTTPException ou ValueError)."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_data  # noqa: E402
import main  # noqa: E402
import app_options  # noqa: E402


def erro_de(fn):
    try:
        return fn()
    except (ValueError, main.HTTPException) as exc:
        return None


limpeza = []
for entrada in [["/data", "/data/"], [" /cache "], ["/a/b", "/a/b"], ["/proc/x"], ["/var/run"], ["/a/../b"], ["/dados com espaco"], ["/"]]:
    limpeza.append({"entrada": entrada, "esperado": erro_de(lambda e=entrada: app_data.clean(e))})

raizes = [{"entrada": v, "esperado": app_data.root_for(v)} for v in ["", "/", "/mnt/disco", "/mnt/disco/"]]
do_app = [
    {"host": "/srv/stacks/meuapp/dados", "app": "meuapp", "esperado": app_data.is_own("/srv/stacks/meuapp/dados", "meuapp")},
    {"host": "/mnt/d/verticelab-stacks/meuapp/x", "app": "meuapp", "esperado": app_data.is_own("/mnt/d/verticelab-stacks/meuapp/x", "meuapp")},
    {"host": "/srv/stacks/outro/dados", "app": "meuapp", "esperado": app_data.is_own("/srv/stacks/outro/dados", "meuapp")},
]

dados = []
CATALOGO = {"meuapp": {"volumes": ["/var/lib/app", "/cache"]}}
for nome, volumes, opcoes_pastas, catalogo in [
    ("catalogo", None, None, CATALOGO),
    ("sem catalogo usa o padrao", None, None, {}),
    ("volumes da tela", ["/x", "/y"], None, CATALOGO),
    ("pasta escolhida tira a de dados", None, ["/cache/"], CATALOGO),
    ("volume invalido", ["/proc"], None, CATALOGO),
]:
    opcoes = None
    if opcoes_pastas is not None:
        opcoes = app_options.Options(host_folders=[{"host": "/srv/x", "container": c, "read_only": False} for c in opcoes_pastas])
    req = main.PublishRequest(app_id="meuapp", image="x", port=80, volumes=volumes, options=opcoes)
    with mock.patch.object(main, "_known_app", side_effect=lambda ref, c=catalogo: c.get(ref, {})):
        esperado = erro_de(lambda r=req: main._data_folders(r))
    dados.append({"nome": nome, "volumes": volumes, "pastas_escolhidas": opcoes_pastas, "catalogo": catalogo, "esperado": esperado})

mantidas = []
COMPOSE = ("services:\n  meuapp:\n    image: x\n    volumes:\n"
           "      - /srv/stacks/meuapp/dados:/var/lib/app\n"
           "      - /mnt/d/verticelab-stacks/meuapp/c:/cache\n"
           "      - /srv/dados/pub:/pub:ro\n")
for nome, opcoes_pastas, com_opcoes in [("sem opcoes devolve tudo", None, False), ("com opcoes filtra", ["/cache"], True), ("com opcoes sem escolhas", [], True)]:
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "App" / "meuapp").mkdir(parents=True)
        (Path(d) / "App" / "meuapp" / "docker-compose.yml").write_text(COMPOSE, encoding="utf-8")
        opcoes = None
        if com_opcoes:
            opcoes = app_options.Options(host_folders=[{"host": "/srv/x", "container": c, "read_only": False} for c in (opcoes_pastas or [])])
        req = main.PublishRequest(app_id="meuapp", image="x", port=80, options=opcoes)
        with mock.patch.object(main, "REPO_DIR", Path(d)):
            esperado = main._kept_mounts(req)
    mantidas.append({"nome": nome, "com_opcoes": com_opcoes, "escolhidas": opcoes_pastas or [], "esperado": esperado})

raiz = []
VOLUMES = [{"mount": "/mnt/d", "read_only": False}, {"mount": "/mnt/so", "read_only": True}]
for nome, instalacao, dados_vol in [("padrao", "", None), ("volume de instalacao", "/mnt/d", None), ("volume so leitura", "/mnt/so", None), ("volume inexistente", "/mnt/x", None), ("dados em outro volume", "", "/mnt/d")]:
    req = main.PublishRequest(app_id="meuapp", image="x", port=80, install_volume=instalacao, data_volume=dados_vol)
    with mock.patch.object(main.host_disks, "install_volumes", return_value=VOLUMES):
        raiz.append({"nome": nome, "instalacao": instalacao, "dados": dados_vol, "esperado": erro_de(lambda r=req: main._data_root(r))})

Path(__file__).parent.joinpath("fixtures", "dados_pastas_casos.json").write_text(
    json.dumps({"limpeza": limpeza, "raizes": raizes, "do_app": do_app, "pastas": dados, "mantidas": mantidas, "raiz_dados": raiz},
               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(limpeza), len(raizes), len(do_app), len(dados), len(mantidas), len(raiz))
