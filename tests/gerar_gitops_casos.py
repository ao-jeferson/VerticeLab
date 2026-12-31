"""Gera tests/fixtures/gitops_drift_casos.json com a saída de app_gitops()["drift"] do Python.

Rodar na raiz: python3 tests/gerar_gitops_casos.py. O repositório é uma pasta temporária com compose de verdade,
e Docker, deploy, histórico e backup são falsos. A paridade com o Rust é testada em backend-rs/src/gitops_drift.rs.
"""
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402

NOME = "meuapp"


def container(image, status="running", name=NOME):
    return {"name": name, "image": image, "status": status, "project": NOME, "service": NOME}


def caso(titulo, *, sincronizado=True, pasta=True, compose=None, implantando=False, containers=None):
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        if sincronizado:
            (repo / ".git").mkdir()
        if pasta and compose is not None:
            (repo / main.APPS_DIR / NOME).mkdir(parents=True)
            (repo / main.APPS_DIR / NOME / "docker-compose.yml").write_text(compose, encoding="utf-8")
        with mock.patch.object(main, "REPO_DIR", repo), \
             mock.patch.object(main.DEPLOYS, "is_running", return_value=implantando), \
             mock.patch.object(main, "_cached_sync", return_value={"containers": containers or []}), \
             mock.patch.object(main.HISTORY, "activity", return_value=[]), \
             mock.patch.object(main.app_backup, "summary", return_value={}), \
             mock.patch.object(main, "_data_warning", return_value=None):
            drift = main.app_gitops(NOME)["drift"]
            try:
                imagens = main._app_service_images(NOME)
            except Exception:
                imagens = None  # o Python não conseguiu ler o compose
    return {"titulo": titulo, "sincronizado": sincronizado, "pasta": pasta, "compose": compose,
            "implantando": implantando, "containers": containers or [], "imagens": imagens, "drift": drift}


COMPOSE_OK = "services:\n  meuapp:\n    image: nginx:1.27\n"


def gerar():
    return [
        caso("sem repositório sincronizado", sincronizado=False, compose=COMPOSE_OK, containers=[container("nginx:1.27")]),
        caso("app sem pasta no repositório", pasta=False, containers=[container("nginx:1.27")]),
        caso("deploy em andamento", compose=COMPOSE_OK, implantando=True, containers=[container("nginx:1.27")]),
        caso("sem container com o nome", compose=COMPOSE_OK, containers=[]),
        caso("imagem igual e rodando", compose=COMPOSE_OK, containers=[container("nginx:1.27")]),
        caso("imagem diferente", compose=COMPOSE_OK, containers=[container("nginx:1.25")]),
        caso("container parado", compose=COMPOSE_OK, containers=[container("nginx:1.27", status="exited")]),
        caso("imagem diferente e parado", compose=COMPOSE_OK, containers=[container("nginx:1.25", status="exited")]),
        caso("prefixo docker.io/library é o mesmo",
             compose="services:\n  meuapp:\n    image: docker.io/library/nginx:1.27\n",
             containers=[container("nginx:1.27")]),
        caso("serviço principal some do compose",
             compose="services:\n  outro:\n    image: redis:7\n", containers=[container("nginx:1.27")]),
        caso("um só serviço com outro nome vale",
             compose="services:\n  web:\n    image: nginx:1.27\n", containers=[container("nginx:1.27")]),
        caso("compose sem serviços", compose="name: x\n", containers=[container("nginx:1.27")]),
        caso("compose que não é YAML válido", compose="services: [\n", containers=[container("nginx:1.27")]),
    ]


if __name__ == "__main__":
    out = ROOT / "tests" / "fixtures" / "gitops_drift_casos.json"
    out.write_text(json.dumps(gerar(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for c in json.loads(out.read_text(encoding="utf-8")):
        print(c["titulo"], "->", c["drift"]["state"], c["drift"]["reason"][:40], len(c["drift"]["items"]))
