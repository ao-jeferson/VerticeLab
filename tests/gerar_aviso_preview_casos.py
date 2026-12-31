"""Gera tests/fixtures/aviso_dados_casos.json chamando main._data_warning real, com REPO_DIR num diretório
temporário que tem o compose gravado. A existência do container entra como parâmetro (o Docker não é provado aqui)."""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import main  # noqa: E402

CASOS = [
    {"nome": "sem compose gravado", "compose": None, "app": "meuapp", "pastas": ["/data"]},
    {"nome": "dados todos salvos", "compose": "services:\n  meuapp:\n    image: x\n    volumes:\n      - /srv/stacks/meuapp/data:/data\n", "app": "meuapp", "pastas": ["/data", "/data/sub"]},
    {"nome": "dados fora do servidor", "compose": "services:\n  meuapp:\n    image: x\n    volumes:\n      - /srv/stacks/meuapp/app:/var/lib/app\n", "app": "meuapp", "pastas": ["/var/lib/app", "/data"]},
]
saida = []
for caso in CASOS:
    with tempfile.TemporaryDirectory() as d:
        raiz = Path(d)
        if caso["compose"] is not None:
            (raiz / main.APPS_DIR / caso["app"]).mkdir(parents=True)
            (raiz / main.APPS_DIR / caso["app"] / "docker-compose.yml").write_text(caso["compose"], encoding="utf-8")
        with mock.patch.object(main, "REPO_DIR", raiz):
            aviso = main._data_warning(caso["app"], caso["pastas"])
    saida.append({"nome": caso["nome"], "compose": caso["compose"], "app": caso["app"], "pastas": caso["pastas"], "aviso": aviso})
Path(__file__).parent.joinpath("fixtures", "aviso_preview_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
for s in saida:
    print(s["nome"], s["aviso"])
