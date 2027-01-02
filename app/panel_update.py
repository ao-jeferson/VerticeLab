"""Atualização do próprio VerticeLab pelas releases publicadas no GitHub.

- Verificação: uma vez por semana (e ao pedir), o painel lê a última release. Só mostra o aviso.
- Instalação: um administrador confirma com a senha. O painel não troca a si mesmo; um
  auxiliar com a imagem atual roda panel_updater.py, que faz a troca e, se algo falhar, volta.

Os arquivos de estado ficam no volume de dados do painel (verticelab-data).
"""
from __future__ import annotations


from __future__ import annotations
import datetime
import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

import docker

import app_backup
import infra_apply
from version import VERSION

REPO = os.getenv("VERTICELAB_REPO_ATUALIZACAO", "ao-jeferson/VerticeLab")
RELEASE_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
DATA = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
CHECK_FILE = DATA / "sistema-verificacao.json"
STATE_FILE = DATA / "sistema-atualizacao.json"
UI_CONTAINER = "verticelab-ui"
HELPER_CONTAINER = "verticelab-atualizador"
EVERY = datetime.timedelta(days=7)
TAG = re.compile(r"^v\d+\.\d+\.\d+$")
STALE = datetime.timedelta(hours=2)


class UpdateError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def _read(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _write(path: Path, values: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(values, ensure_ascii=False, indent=2))
    os.replace(tmp, path)


def parse(tag: str) -> tuple[int, int, int] | None:
    if not TAG.match(tag or ""):
        return None
    return tuple(int(parte) for parte in tag[1:].split("."))  # type: ignore[return-value]


def _atual() -> tuple[int, int, int]:
    return parse(f"v{VERSION}") or (0, 0, 0)


def is_clone() -> bool:
    # O container só enxerga infra/, não o .git ao lado dele. O install.sh grava VERTICELAB_CLONE=1 no .env
    # quando a instalação é um clone; o caminho do .git fica como reserva para quem roda fora do container.
    if os.getenv("VERTICELAB_CLONE", "") == "1":
        return True
    return (Path(infra_apply.infra_dir()).parent / ".git").exists()


def _fetch_latest() -> dict:
    pedido = urllib.request.Request(RELEASE_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": "VerticeLab"})
    with urllib.request.urlopen(pedido, timeout=20) as resposta:
        dados = json.load(resposta)
    tag = dados.get("tag_name", "")
    if parse(tag) is None:
        raise UpdateError(f"a última release tem um nome fora do padrão: {tag!r}", 502)
    return {
        "tag": tag,
        "nome": dados.get("name") or tag,
        "publicada_em": dados.get("published_at", ""),
        "link": dados.get("html_url", ""),
        "notas": (dados.get("body") or "")[:6000],
    }


def verificar() -> dict:
    """Consulta o GitHub. Se falhar, guarda o erro e mantém a última versão vista."""
    anterior = _read(CHECK_FILE)
    agora = _now().isoformat(timespec="seconds")
    try:
        ultima = _fetch_latest()
        _write(CHECK_FILE, {"verificada_em": agora, "ultima": ultima, "erro": ""})
    except (OSError, ValueError, UpdateError) as exc:
        mensagem = f"não consegui ler as releases do GitHub: {exc}"
        print(f"[atualização do sistema] {mensagem}", flush=True)
        _write(CHECK_FILE, {"verificada_em": agora, "ultima": anterior.get("ultima"), "erro": mensagem})
        raise UpdateError(mensagem, 502)
    return view()


def due(verificada_em: str | None, now: datetime.datetime | None = None) -> bool:
    """Vez de verificar: nunca verificou, ou a última verificação passou de uma semana."""
    if not verificada_em:
        return True
    try:
        passada = datetime.datetime.fromisoformat(verificada_em)
    except ValueError:
        return True
    return (now or _now()) - passada >= EVERY


def _helper_running(client: docker.DockerClient) -> bool:
    try:
        return client.containers.get(HELPER_CONTAINER).status in ("running", "created")
    except docker.errors.NotFound:
        return False


def _state() -> dict:
    estado = _read(STATE_FILE)
    if estado.get("estado") == "executando":
        try:
            with docker.from_env() as client:
                ativo = _helper_running(client)
        except docker.errors.DockerException:
            ativo = True
        iniciada = estado.get("iniciada_em") or ""
        antiga = False
        try:
            antiga = _now() - datetime.datetime.fromisoformat(iniciada) > STALE
        except ValueError:
            antiga = True
        # Se o auxiliar sumiu sem terminar (reinício do servidor, por exemplo), não fica "em andamento" para sempre.
        if not ativo and antiga:
            estado = {**estado, "estado": "interrompida", "erro": "o auxiliar parou antes de terminar. Veja a cópia da versão anterior antes de mexer."}
    return estado


def view() -> dict:
    verificacao = _read(CHECK_FILE)
    _atualiza_se_velha(verificacao.get("verificada_em"))
    ultima = verificacao.get("ultima")
    disponivel = bool(ultima) and (parse(ultima["tag"]) or (0, 0, 0)) > _atual()
    return {
        "versao": VERSION,
        "clone_git": is_clone(),
        "verificada_em": verificacao.get("verificada_em"),
        "erro": verificacao.get("erro", ""),
        "ultima": ultima,
        "disponivel": disponivel,
        "atualizacao": _state(),
    }


def instalar(tag: str, actor: str) -> None:
    if not is_clone():
        raise UpdateError("Esta instalação não é um clone do Git. Atualize pela pasta nova do release, como mostra a documentação.")
    ultima = _read(CHECK_FILE).get("ultima") or {}
    if ultima.get("tag") != tag:
        raise UpdateError("A versão mudou desde a última verificação. Verifique de novo antes de instalar.")
    if parse(tag) is None:
        raise UpdateError("Nome de versão inválido.")
    if parse(tag) <= _atual():
        raise UpdateError("Esta versão já está em uso.")
    if _state().get("estado") == "executando":
        raise UpdateError("Já há uma atualização do sistema em andamento.", 409)
    ocupado = app_backup.status()
    if ocupado["job"] or ocupado["queue"]:
        raise UpdateError("Há backups ou restaurações de apps em andamento. Espere terminarem.", 409)
    _lanca(tag, actor)


def _lanca(tag: str, actor: str) -> None:
    infra = str(infra_apply.infra_dir())
    repo = str(Path(infra).parent)
    client = docker.from_env()
    ui = client.containers.get(UI_CONTAINER)
    imagem = ui.attrs["Config"]["Image"]
    dados = next((m["Name"] for m in ui.attrs.get("Mounts", []) if m.get("Destination") == "/var/lib/verticelab"), "")
    if not dados:
        raise UpdateError("Não encontrei o volume de dados do painel.", 500)
    _write(STATE_FILE, {"tag": tag, "versao_nova": tag.lstrip("v"), "estado": "executando", "passos": [],
                        "erro": "", "por": actor, "iniciada_em": _now().isoformat(timespec="seconds"), "terminada_em": ""})
    try:
        client.containers.get(HELPER_CONTAINER).remove(force=True)
    except docker.errors.NotFound:
        pass
    client.containers.run(
        imagem,
        # A espera deixa a resposta HTTP sair antes de o painel parar.
        command=["sh", "-c", 'sleep 2; exec "$@"', "sh", "python", "-I", "/app/panel_updater.py", tag],
        name=HELPER_CONTAINER,
        detach=True,
        auto_remove=True,
        network="proxy",
        environment={
            "VERTICELAB_HOST_INFRA": infra,
            "VERTICELAB_DATA_DIR": "/var/lib/verticelab",
            "VERTICELAB_OVERLAYS": ",".join(infra_apply.compose_overlays()),
            "VERTICELAB_POR": actor,
        },
        volumes={
            "/var/run/docker.sock": {"bind": "/var/run/docker.sock", "mode": "rw"},
            infra: {"bind": infra, "mode": "rw"},
            repo: {"bind": repo, "mode": "rw"},
            dados: {"bind": "/var/lib/verticelab", "mode": "rw"},
            "/srv/backups": {"bind": "/srv/backups", "mode": "rw"},
        },
    )


_checando = threading.Lock()
RECHECK = datetime.timedelta(hours=1)


def _velha(verificada_em: str | None) -> bool:
    if not verificada_em:
        return True
    try:
        return _now() - datetime.datetime.fromisoformat(verificada_em) >= RECHECK
    except ValueError:
        return True


def _atualiza_se_velha(verificada_em: str | None) -> None:
    """Quem abre a tela vê a última release de verdade: se a leitura tem mais de uma hora, relê em segundo plano.
    A verificação semanal continua valendo para o aviso automático."""
    if not _velha(verificada_em) or not _checando.acquire(blocking=False):
        return

    def roda() -> None:
        try:
            verificar()
        except Exception as exc:  # o erro já fica em CHECK_FILE
            print(f"[atualização do sistema] {type(exc).__name__}: {exc}", flush=True)
        finally:
            _checando.release()

    threading.Thread(target=roda, daemon=True, name="panel-update-view").start()


def _loop() -> None:
    time.sleep(120)
    while True:
        try:
            if due(_read(CHECK_FILE).get("verificada_em")):
                verificar()
        except UpdateError:
            pass  # já registrado em CHECK_FILE
        except Exception as exc:
            print(f"[atualização do sistema] {type(exc).__name__}: {exc}", flush=True)
        time.sleep(6 * 3600)


def start() -> None:
    threading.Thread(target=_loop, daemon=True, name="panel-update-check").start()
