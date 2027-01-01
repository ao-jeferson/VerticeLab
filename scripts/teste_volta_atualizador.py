"""[R12] Prova de volta automática do atualizador, no job docker-rust do CI (containers de verdade).

Como funciona:
- O painel que está no ar é a versão atual do repositório (compose do CI já de pé).
- A "versão falsa" é um nome de tag que o atualizador espera e que o painel nunca vai responder
  (`4.99.0-falsa`). Assim, `_saudavel` nunca vê essa versão e a troca falha de forma real, depois
  do build e do recreate do container, no mesmo caminho que um release ruim seguiria.
- O atualizador então volta sozinho: imagem anterior, banco, dados e compose da versão anterior.

Passos que o CI não cobre e que são simulados aqui, com motivo:
- `_confere_versao_no_codigo`: o app/version.py do repositório não diz a versão falsa, então a
  conferência é pulada. Nada mais do código de volta é desligado.
- `HEALTH_SECONDS`: reduzido para 120 s, só para o teste não esperar 180 s.
- `STATE_FILE` e `BACKUPS`: apontam para pasta temporária, para não gravar no servidor.

Se o teste falhar, o CI mostra o estado e o passo; este arquivo não toca o servidor real.
"""

import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "app"))

import panel_updater  # noqa: E402

VERSAO_FALSA = "4.99.0-falsa"
_URLOPEN_ORIGINAL = urllib.request.urlopen


def _urlopen_local(url, timeout=None, **kwargs):
    """O atualizador consulta o painel pelo nome do container (verticelab-ui), que só resolve dentro da
    rede do Docker. Este script roda no runner, então o nome vira 127.0.0.1 (porta 8000 publicada no CI)."""
    return _URLOPEN_ORIGINAL(str(url).replace(f"//{panel_updater.UI}:", "//127.0.0.1:"), timeout=timeout, **kwargs)
BASE = "http://127.0.0.1:8100"
SENHA_ADMIN = "senha-ci-admin-12345"  # a mesma criada pelo passo de paridade do job
JAR = Path(tempfile.gettempdir()) / "vl-volta-admin.jar"


def _login() -> None:
    """Entra como administrador pela frente Rust, como o passo de paridade já faz."""
    corpo = json.dumps({"username": "admin", "password": SENHA_ADMIN})
    res = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-c", str(JAR), "-X", "POST",
         "-H", "Content-Type: application/json", "-d", corpo, f"{BASE}/api/auth/login"],
        capture_output=True, text=True,
    )
    if res.stdout.strip() != "200":
        raise RuntimeError(f"login do administrador falhou: {res.stdout.strip()}")


def _lista(caminho: str, chave: str) -> int:
    """Conta os itens de uma rota de lista. Aceita lista pura ou objeto com a chave indicada."""
    res = subprocess.run(["curl", "-s", "-b", str(JAR), f"{BASE}{caminho}"], capture_output=True, text=True)
    if not res.stdout.strip():
        raise RuntimeError(f"{caminho} sem resposta")
    dados = json.loads(res.stdout)
    if isinstance(dados, list):
        return len(dados)
    if isinstance(dados, dict) and isinstance(dados.get(chave), list):
        return len(dados[chave])
    raise RuntimeError(f"{caminho} não devolveu uma lista: {str(dados)[:200]}")


def _garante_chaves() -> None:
    """O compose da versão nova lê as variáveis do infra/.env (o atualizador só passa PATH, HOME e Docker
    ao compose). No CI esse arquivo é de teste e não tem todas as chaves; faltantes são acrescentadas aqui,
    só no .env do CI: a senha do Postgres e o caminho da infra."""
    env = Path(panel_updater.INFRA) / ".env"
    texto = env.read_text() if env.exists() else ""
    presentes = {linha.split("=", 1)[0] for linha in texto.splitlines() if "=" in linha}
    faltam = {
        "VERTICELAB_PG_PASSWORD": os.environ.get("VERTICELAB_PG_PASSWORD", "teste-ci-senha"),
        "VERTICELAB_HOST_INFRA": str(panel_updater.INFRA),
    }
    linhas = [f"{k}={v}" for k, v in faltam.items() if k not in presentes]
    if not linhas:
        return
    sep = "\n" if texto and not texto.endswith("\n") else ""
    env.write_text(texto + sep + "\n".join(linhas) + "\n")


def _cria(caminho: str, corpo: dict) -> None:
    """Cria um item pela API, como o painel faz. Corpo igual ao que o Rust aceita (shortcuts.rs, widgets_api.rs)."""
    res = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "-b", str(JAR), "-X", "POST",
         "-H", "Content-Type: application/json", "-d", json.dumps(corpo), f"{BASE}{caminho}"],
        capture_output=True, text=True,
    )
    if res.stdout.strip() not in ("200", "201"):
        raise RuntimeError(f"criar em {caminho} falhou: {res.stdout.strip()}")


def _semeia() -> None:
    """Um atalho e um widget de nota, para a contagem ter o que conferir depois da volta."""
    _cria("/api/shortcuts", {"name": "Teste CI", "url": "https://example.invalid/ci"})
    _cria("/api/widgets", {"kind": "notes", "title": "Nota de teste CI", "target": ""})


def _contagens() -> dict:
    return {"atalhos": _lista("/api/shortcuts", "shortcuts"), "widgets": _lista("/api/widgets", "widgets")}


def _garante_modulo_docker() -> None:
    """O atualizador importa o módulo docker para ler a opção do SSO. No Python do runner ele não vem
    instalado, e cada passo mostrava o aviso. Instala só no Python deste teste; o atualizador não muda."""
    try:
        import docker  # noqa: F401
        return
    except ImportError:
        pass
    for extra in ([], ["--break-system-packages"]):
        if subprocess.run([sys.executable, "-m", "pip", "install", "-q", *extra, "docker"]).returncode == 0:
            return
    print("Não consegui instalar o módulo docker para o Python do teste.")


def main() -> int:
    _garante_modulo_docker()
    # Vale para o teste inteiro, inclusive a leitura da versão antes e depois da volta.
    urllib.request.urlopen = _urlopen_local
    antes = subprocess.run(["docker", "inspect", "-f", "{{.Image}}", panel_updater.UI], capture_output=True, text=True).stdout.strip()
    if not antes:
        print("O container do painel não está de pé. Nada a testar.")
        return 1
    versao_em_uso = panel_updater._versao_em_uso()
    print(f"Versão no ar antes do teste: {versao_em_uso}")
    _garante_chaves()
    _login()
    _semeia()
    antes_dados = _contagens()
    print(f"Antes da troca: {antes_dados}")
    commit = subprocess.run(["git", "-C", str(RAIZ), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    with tempfile.TemporaryDirectory() as pasta_teste:
        backups = Path(pasta_teste) / "backups"
        with mock.patch.object(urllib.request, "urlopen", _urlopen_local), \
                mock.patch.object(panel_updater, "STATE_FILE", Path(pasta_teste) / "estado.json"), \
                mock.patch.object(panel_updater, "ESTADO", {}), \
                mock.patch.object(panel_updater, "BACKUPS", backups), \
                mock.patch.object(panel_updater, "HEALTH_SECONDS", 120), \
                mock.patch.object(panel_updater, "_confere_versao_no_codigo", lambda versao: None), \
                mock.patch.object(panel_updater, "_poda_copias", lambda atual: None), \
                mock.patch.object(panel_updater.time, "sleep", lambda s: None), \
                mock.patch.object(panel_updater, "_versao", return_value=VERSAO_FALSA), \
                mock.patch.object(panel_updater, "_versao_em_uso", return_value=versao_em_uso):
            panel_updater.aplica(VERSAO_FALSA, commit)
            estado = dict(panel_updater.ESTADO)

    depois = subprocess.run(["docker", "inspect", "-f", "{{.Image}}", panel_updater.UI], capture_output=True, text=True).stdout.strip()
    versao_depois = panel_updater._versao_em_uso()
    _login()
    depois_dados = _contagens()
    print(f"Depois da volta: {depois_dados}")
    print(json.dumps({"estado": estado.get("estado"), "erro": estado.get("erro", "")[:300], "passos": estado.get("passos", [])[-8:]}, ensure_ascii=False, indent=2))

    falhas = []
    if estado.get("estado") != "revertida":
        falhas.append(f"estado esperado 'revertida', veio {estado.get('estado')!r}")
    if versao_depois != versao_em_uso:
        falhas.append(f"versão depois da volta é {versao_depois!r}, esperava {versao_em_uso!r}")
    if not depois:
        falhas.append("o container do painel não voltou")
    if antes_dados["atalhos"] < 1 or antes_dados["widgets"] < 1:
        falhas.append(f"dados de teste não entraram: {antes_dados}")
    if depois_dados != antes_dados:
        falhas.append(f"contagens mudaram: antes {antes_dados}, depois {depois_dados}")
    if falhas:
        print("FALHOU: " + "; ".join(falhas))
        return 1
    print("Volta automática provada no CI: versão falsa falhou e o painel voltou à versão anterior.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
