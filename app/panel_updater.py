"""Atualiza o painel do VerticeLab para uma release, com volta automática.

Roda num container auxiliar criado pelo painel (ver panel_update.py). Usa só a biblioteca
padrão: a imagem em uso pode ser a versão antiga, e a atualização roda o código da versão
nova, que está na pasta do clone.

Ordem:
1. Atualiza o clone do Git para a tag (o mesmo que `git pull`, só avança, sem alterações locais).
2. Confere o compose da versão nova. Se estiver errado, para antes de mexer em qualquer coisa.
3. Copia o banco (pg_dump) e a pasta de dados do painel, e guarda a imagem atual.
4. Constrói a imagem nova com o painel atual ainda no ar.
5. Troca só o container verticelab-ui e espera ele responder com a versão nova.
6. Se a troca ou a espera falharem, volta o clone, a imagem, o banco e os dados da cópia.

Apps, Komodo, Kopia, Traefik e o Postgres não são recriados aqui. Uso (dentro do container):
    python -I panel_updater.py vX.Y.Z
"""
from __future__ import annotations


from __future__ import annotations
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

DATA = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
STATE_FILE = DATA / "sistema-atualizacao.json"
BACKUPS = Path(os.getenv("VERTICELAB_BACKUPS", "/srv/backups/verticelab-sistema"))
INFRA = Path(os.getenv("VERTICELAB_HOST_INFRA", ""))
REPO = INFRA.parent
OVERLAYS = [nome for nome in os.getenv("VERTICELAB_OVERLAYS", "").split(",") if nome]
UI = "verticelab-ui"
PG = "verticelab-postgres"
IMAGE = "verticelab-verticelab-ui"
PREVIOUS = f"{IMAGE}:anterior"
KEEP_BACKUPS = 3
HEALTH_SECONDS = 180
CAIU = ("exited", "dead", "restarting")
GIT = ["git", "-c", "safe.directory=*", "-C", str(REPO)]


class Falha(Exception):
    """Erro esperado: a mensagem vai para a tela."""


def _agora() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _le() -> dict:
    try:
        return json.loads(STATE_FILE.read_text())
    except (OSError, ValueError):
        return {}


ESTADO: dict = {}


def _salva() -> None:
    """Grava o estado a partir da memória: a restauração dos dados também traz um arquivo antigo."""
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(ESTADO, ensure_ascii=False, indent=2))
    os.replace(tmp, STATE_FILE)


def _passo(texto: str) -> None:
    print(f"[atualização] {texto}", flush=True)
    ESTADO["passo"] = texto
    ESTADO["passos"] = (ESTADO.get("passos", []) + [f"{_agora()}  {texto}"])[-40:]
    _salva()


def _fim(estado: str, erro: str = "") -> None:
    ESTADO.update(estado=estado, erro=erro, terminada_em=_agora())
    _salva()


def _run(cmd: list[str], env: dict | None = None, stdin=None, stdout=None, timeout: int = 1800) -> subprocess.CompletedProcess:
    if stdout is not None:
        return subprocess.run(cmd, env=env, stdin=stdin, stdout=stdout, stderr=subprocess.PIPE, text=True, timeout=timeout)
    return subprocess.run(cmd, env=env, stdin=stdin, capture_output=True, text=True, timeout=timeout)


def _erro_de(res: subprocess.CompletedProcess) -> str:
    return ((res.stderr or "") + (res.stdout or "")).strip()[-400:].rstrip(".") or "sem detalhes"


def _ambiente() -> dict:
    keep = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")
    return {chave: os.environ[chave] for chave in keep if chave in os.environ}


def _sso_overlays() -> list[str]:
    """Overlay da rota do SSO para a atualização. Com a opção desligada, volta vazio sem importar nada.
    Ligada, mas sem conseguir importar ou decidir, a atualização segue sem a rota e avisa: a rota volta
    na próxima atualização que conseguir, e não trava o painel."""
    try:
        import admin_sync

        if admin_sync.read_setting("VERTICELAB_SSO") != "1":
            return []
    except Exception as exc:  # não deu para ler a opção: segue como desligada
        print(f"[atualização] não deu para ler a opção do SSO ({exc}); seguindo sem a rota.", file=sys.stderr, flush=True)
        return []
    try:
        import admin_sync
        import infra_apply

        return infra_apply.sso_overlay(
            domain=admin_sync.read_setting("DOMAIN") or "",
            sso_on=True,
            authelia_on=infra_apply._authelia_on(),
            secret=admin_sync.read_setting("VERTICELAB_PROXY_SECRET") or "",
        )
    except Exception as exc:
        print(f"[atualização] SSO ligado, mas a rota não pôde ser decidida ({type(exc).__name__}: {exc}). "
              "A atualização segue sem a rota do SSO; ela volta na próxima atualização que conseguir.",
              file=sys.stderr, flush=True)
        return []


def _panel_routes_overlays() -> list[str]:
    """Rotas extras do painel [C18]: regenera o overlay da configuração persistida no
    infra/.env e inclui sempre, para a rota extra sobreviver à atualização."""
    try:
        import admin_sync
        import panel_routes

        domain = admin_sync.read_setting("DOMAIN") or ""
        extras = panel_routes.parse_extras(admin_sync.read_setting(panel_routes.ENV_KEY), domain)
        return [panel_routes.OVERLAY] if panel_routes.write_overlay(INFRA, domain, extras) else []
    except Exception as exc:
        print(f"[atualização] rotas extras do painel não aplicadas ({exc}).", file=sys.stderr, flush=True)
        return []


def _compose(*args: str, commit: str = "") -> subprocess.CompletedProcess:
    files = ["-f", str(INFRA / "docker-compose.yml")]
    for nome in _panel_routes_overlays():
        files += ["-f", str(INFRA / nome)]
    for nome in OVERLAYS:
        files += ["-f", str(INFRA / nome)]
    # A rota do SSO só entra com a opção ligada. Desligada, o atualizador nem tenta importar nada.
    for nome in _sso_overlays():
        files += ["-f", str(INFRA / nome)]
    env = _ambiente()
    if commit:
        env["VERTICELAB_COMMIT"] = commit
    cmd = ["docker", "compose", *files, "--env-file", str(INFRA / ".env"), "--profile", "deps", *args]
    return _run(cmd, env=env)


def _containers() -> set[str]:
    res = _run(["docker", "ps", "--format", "{{.Names}}"])
    return set(res.stdout.split()) if res.returncode == 0 else set()


def _versao(tag: str) -> str:
    return tag.lstrip("v")


def _estado_do_ui() -> str:
    """Estado do container do painel (running, exited, restarting...). Vazio se não achar."""
    res = _run(["docker", "inspect", "-f", "{{.State.Status}}", UI])
    return res.stdout.strip() if res.returncode == 0 else ""


def _saudavel(versao: str) -> bool:
    """Espera o painel responder com a versão. Desiste logo se o container parar ou ficar reiniciando,
    em vez de esperar o prazo inteiro antes de voltar."""
    fim = time.time() + HEALTH_SECONDS
    while time.time() < fim:
        if _estado_do_ui() in CAIU:
            return False
        try:
            with urllib.request.urlopen(f"http://{UI}:8000/api/health", timeout=5) as resposta:
                if json.load(resposta).get("version") == versao:
                    return True
        except (OSError, ValueError):
            pass
        time.sleep(3)
    return False


def _pendentes() -> list[str]:
    """Arquivos rastreados com alteração que o Git ainda não tem num commit."""
    res = _run([*GIT, "status", "--porcelain", "--untracked-files=no"])
    if res.returncode != 0:
        raise Falha(f"não consegui ler o Git: {_erro_de(res)}")
    return [linha[3:] for linha in res.stdout.splitlines() if linha.strip()]


def _salva_pendentes(arquivos: list[str], tag: str) -> dict:
    """Guarda as alterações pendentes antes de avançar: cópia do diff no volume de dados e commit numa branch de salvamento.
    Nada é apagado. Se o commit falhar, levanta Falha e o clone não sai do lugar."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    pasta = DATA / "gitops-pendente"
    pasta.mkdir(parents=True, exist_ok=True)
    diff = _run([*GIT, "diff", "HEAD", "--binary"])
    if diff.returncode != 0:
        raise Falha(f"não consegui copiar as alterações pendentes: {_erro_de(diff)}")
    copia = pasta / f"{stamp}.diff"
    copia.write_text(diff.stdout)
    original = _run([*GIT, "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    sha_original = _run([*GIT, "rev-parse", "HEAD"]).stdout.strip()
    branch = f"feature/salvar-gitops-{stamp}"
    autor = ["-c", "user.name=VerticeLab", "-c", "user.email=verticelab@localhost"]

    def volta() -> None:
        if original and original != "HEAD":
            _run([*GIT, "switch", original])
        else:
            _run([*GIT, "switch", "--detach", sha_original])

    if _run([*GIT, "switch", "-c", branch]).returncode != 0:
        raise Falha(f"não consegui criar a branch {branch} para salvar as alterações")
    try:
        add = _run([*GIT, "add", "-u"])
        if add.returncode != 0:
            raise Falha(f"não consegui preparar as alterações para salvar: {_erro_de(add)}")
        res = _run([*GIT, *autor, "commit", "-q", "-m", f"Salvar alterações pendentes antes da atualização para {tag}"])
        if res.returncode != 0:
            raise Falha(f"não consegui salvar as alterações no commit: {_erro_de(res)}")
        sha = _run([*GIT, "rev-parse", "--short", "HEAD"]).stdout.strip()
    except Falha:
        volta()
        raise
    volta()
    return {"branch": branch, "commit": sha, "arquivos": arquivos, "copia": str(copia), "quando": _agora()}


def _git_atualiza(tag: str) -> tuple[str, str]:
    """Avança o clone até a tag. Devolve (commit antigo, commit da tag). Alterações pendentes do GitOps são salvas antes."""
    pendentes = _pendentes()
    if pendentes:
        _passo(f"Salvando {len(pendentes)} alteração(ões) pendente(s) do GitOps antes de atualizar")
        ESTADO["salvo"] = _salva_pendentes(pendentes, tag)
        _salva()
        _passo(f"Alterações salvas na branch {ESTADO['salvo']['branch']} (commit {ESTADO['salvo']['commit']})")
    antigo = _run([*GIT, "rev-parse", "HEAD"]).stdout.strip()
    busca = _run([*GIT, "fetch", "--tags", "--quiet", "origin"], timeout=300)
    if busca.returncode != 0:
        raise Falha(f"não consegui buscar as versões no GitHub: {_erro_de(busca)}")
    nova = _run([*GIT, "rev-parse", "--verify", "--quiet", f"{tag}^{{commit}}"]).stdout.strip()
    if not nova:
        raise Falha(f"a tag {tag} não existe no clone")
    if _run([*GIT, "merge-base", "--is-ancestor", antigo, nova]).returncode != 0:
        raise Falha("o clone tem commits que a versão nova não tem. Atualize pelo Git à mão.")
    res = _run([*GIT, "merge", "--ff-only", "--quiet", nova])
    if res.returncode != 0:
        raise Falha(f"não consegui avançar o clone: {_erro_de(res)}")
    return antigo, nova


def _git_volta(antigo: str) -> None:
    res = _run([*GIT, "reset", "--keep", antigo])
    if res.returncode != 0:
        raise Falha(f"não consegui voltar o clone: {_erro_de(res)}")


def _confere_versao_no_codigo(versao: str) -> None:
    texto = (REPO / "app" / "version.py").read_text()
    if f'VERSION = "{versao}"' not in texto:
        raise Falha(f"app/version.py da tag não diz {versao}")


def _copia(pasta: Path, antiga_id: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    shutil.copy2(INFRA / ".env", pasta / "infra.env")
    os.chmod(pasta / "infra.env", 0o600)
    with open(pasta / "banco.sql", "w") as saida:
        res = _run(["docker", "exec", PG, "pg_dump", "-U", "verticelab", "-d", "verticelab", "--clean", "--if-exists"], stdout=saida)
    if res.returncode != 0 or (pasta / "banco.sql").stat().st_size == 0:
        raise Falha(f"não consegui copiar o banco: {_erro_de(res)}")
    res = _run(["docker", "cp", f"{UI}:/var/lib/verticelab", str(pasta / "dados")])
    if res.returncode != 0:
        raise Falha(f"não consegui copiar os dados do painel: {_erro_de(res)}")
    res = _run(["docker", "tag", antiga_id, PREVIOUS])
    if res.returncode != 0:
        raise Falha(f"não consegui guardar a imagem atual: {_erro_de(res)}")


def _poda_copias(atual: Path) -> None:
    pastas = sorted(p for p in BACKUPS.iterdir() if p.is_dir() and p != atual)
    for antiga in pastas[: max(0, len(pastas) - (KEEP_BACKUPS - 1))]:
        shutil.rmtree(antiga, ignore_errors=True)


def _reverte(antigo_git: str, antiga_id: str, pasta: Path, versao_antiga: str) -> None:
    _passo("Parando o painel da versão nova")
    _compose("stop", UI)
    _passo("Voltando o clone e a imagem da versão anterior")
    _git_volta(antigo_git)
    res = _run(["docker", "tag", antiga_id, f"{IMAGE}:latest"])
    if res.returncode != 0:
        raise Falha(f"não consegui voltar a imagem: {_erro_de(res)}")
    _passo("Voltando o banco e os dados do painel")
    with open(pasta / "banco.sql") as entrada:
        res = _run(["docker", "exec", "-i", PG, "psql", "-q", "-v", "ON_ERROR_STOP=1", "-U", "verticelab", "-d", "verticelab"], stdin=entrada)
    if res.returncode != 0:
        raise Falha(f"não consegui voltar o banco: {_erro_de(res)}")
    res = _run(["docker", "cp", f"{pasta / 'dados'}/.", f"{UI}:/var/lib/verticelab/"])
    if res.returncode != 0:
        raise Falha(f"não consegui voltar os dados do painel: {_erro_de(res)}")
    _salva()
    _passo("Subindo o painel da versão anterior")
    res = _compose("up", "-d", "--no-build", "--no-deps", "--force-recreate", UI)
    if res.returncode != 0:
        raise Falha(f"não consegui subir o painel anterior: {_erro_de(res)}")
    if not _saudavel(versao_antiga):
        raise Falha(f"o painel anterior também não respondeu. Veja: docker logs {UI}")


def aplica(tag: str, antigo_git: str) -> None:
    """Passos 2 a 6. O clone já está na tag, e este arquivo já é o da versão nova."""
    versao = _versao(tag)
    antes = _containers()
    antiga_id = ""
    pasta: Path | None = None
    trocou = False
    try:
        commit = _run([*GIT, "rev-parse", "--short", "HEAD"]).stdout.strip()
        ESTADO.update(commit=commit, commit_anterior=antigo_git[:7], versao_anterior=_versao_em_uso())
        _salva()
        _confere_versao_no_codigo(versao)
        _passo("Conferindo o compose da versão nova")
        res = _compose("config", "-q", commit=commit)
        if res.returncode != 0:
            raise Falha(f"o compose da versão nova não passou na conferência: {_erro_de(res)}")
        antiga_id = _run(["docker", "inspect", "-f", "{{.Image}}", UI]).stdout.strip()
        if not antiga_id:
            raise Falha(f"o container {UI} não foi encontrado")
        pasta = BACKUPS / f"{time.strftime('%Y%m%d-%H%M%S')}-de-{ESTADO['versao_anterior']}-para-{versao}"
        ESTADO["copia"] = str(pasta)
        _passo("Copiando o banco e os dados do painel")
        _copia(pasta, antiga_id)
        _passo("Construindo a imagem da versão nova. O painel atual segue no ar")
        res = _compose("build", UI, commit=commit)
        if res.returncode != 0:
            raise Falha(f"a construção da imagem falhou: {_erro_de(res)}")
        _passo("Trocando o painel pela versão nova")
        trocou = True
        res = _compose("up", "-d", "--no-build", "--no-deps", "--force-recreate", UI, commit=commit)
        if res.returncode != 0:
            raise Falha(f"a troca do painel falhou: {_erro_de(res)}")
        _passo("Esperando o painel responder com a versão nova")
        if not _saudavel(versao):
            raise Falha("o painel não respondeu com a versão nova")
        _passo("Conferindo os apps")
        time.sleep(10)
        sumiram = sorted(antes - _containers())
        ESTADO["apps_sumiram"] = sumiram
        if sumiram:
            _passo("Alguns containers não estão rodando: " + ", ".join(sumiram) + ". Confira os apps")
        _poda_copias(pasta)
        _fim("concluida")
        _passo("Atualização concluída")
    except Falha as exc:
        if not trocou:
            _passo(f"Não atualizou: {exc}. O painel segue na versão anterior")
            _fim("falhou", str(exc))
            return
        _passo(f"Falhou: {exc}. Voltando à versão anterior")
        try:
            _reverte(antigo_git, antiga_id, pasta, ESTADO.get("versao_anterior", ""))
            _fim("revertida", str(exc))
            _passo("Voltou à versão anterior")
        except Falha as exc2:
            _passo(f"Não consegui voltar sozinho: {exc2}. A cópia está em {pasta}")
            _fim("falhou_reverter", f"{exc}; {exc2}")


def _versao_em_uso() -> str:
    """Versão do painel no ar, para lembrar à qual voltar."""
    try:
        with urllib.request.urlopen(f"http://{UI}:8000/api/health", timeout=5) as resposta:
            return json.load(resposta).get("version", "")
    except (OSError, ValueError):
        return ""


def main(argv: list[str]) -> int:
    """Primeira passada (esta imagem): atualiza o clone e passa a execução para o arquivo novo.

    Assim, correções do próprio atualizador entram com a versão que ele instala.
    """
    global ESTADO
    if len(argv) == 4 and argv[1] == "--aplicar":
        tag, antigo = argv[2], argv[3]
        ESTADO = _le()
        aplica(tag, antigo)
        return 0 if ESTADO.get("estado") == "concluida" else 1
    if len(argv) != 2 or not argv[1].startswith("v"):
        print("uso: panel_updater.py vX.Y.Z", file=sys.stderr)
        return 2
    tag = argv[1]
    BACKUPS.mkdir(parents=True, exist_ok=True)
    ESTADO = {"tag": tag, "versao_nova": _versao(tag), "estado": "executando", "passos": [],
              "erro": "", "por": os.getenv("VERTICELAB_POR", ""), "iniciada_em": _agora(), "terminada_em": ""}
    _salva()
    try:
        _passo("Conferindo o clone e buscando a versão no GitHub")
        antigo, _nova = _git_atualiza(tag)
    except Falha as exc:
        _passo(f"Não atualizou: {exc}. O painel segue na versão anterior")
        _fim("falhou", str(exc))
        return 1
    # Sai do código desta imagem: a execução continua no arquivo que a versão nova traz.
    os.execv(sys.executable, [sys.executable, "-I", str(REPO / "app" / "panel_updater.py"), "--aplicar", tag, antigo])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
