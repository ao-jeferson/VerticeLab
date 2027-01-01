"""Gera tests/fixtures/host_escritas_casos.json com as rotas reais de escrita de app/api/host.py.

Cada caso chama a rota pelo FastAPI (TestClient), com o auxiliar do host, o Docker, os volumes
e o SMART falsos: nada toca um servidor real. A fixture guarda status, corpo, cada comando
pedido ao host (script, argumentos e prazo), as podas do Docker e os registros de auditoria.
O Rust (backend-rs/src/host_escritas.rs) roda os mesmos casos e tem de dar o mesmo resultado.
Fora daqui: panel-update (atualizador, só com a volta provada) e disk-usage (job em memória).

Uso: python3 -I scripts/gera-fixture-host-escritas.py (com fastapi, httpx e docker instalados)
"""
import json
import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))
os.environ["VERTICELAB_DATA_DIR"] = tempfile.mkdtemp(prefix="vl-host-escritas-")

import docker  # noqa: E402  (pacote real; só o acesso ao Docker é trocado)
from fastapi import FastAPI, HTTPException  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import host_admin  # noqa: E402
import host_helper  # noqa: E402
import host_storage  # noqa: E402
import host_union  # noqa: E402
from api import host as rotas  # noqa: E402

SENHA = "senha-certa-de-teste"
ATOR = "admin"

SCRIPTS = {
    "HOSTNAME": host_admin.HOSTNAME_SCRIPT,
    "CHECK": host_admin.CHECK_SCRIPT,
    "UNIT": host_admin.UNIT_SCRIPT,
    "INSTALL_COMMAND": host_admin.INSTALL_COMMAND,
    "AUTO_ON_COMMAND": host_admin.AUTO_ON_COMMAND,
    "AUTO_OFF": host_admin.AUTO_OFF_SCRIPT,
    "TIMEZONE": host_admin.TIMEZONE_SCRIPT,
    "POWER": host_admin.POWER_SCRIPT,
    "SERVICES": host_admin.SERVICES_SCRIPT,
    "RESTART": 'exec systemctl restart -- "$1"',
    "RUN_journal": host_admin.RUN_SCRIPTS["journal"],
    "RUN_apt": host_admin.RUN_SCRIPTS["apt"],
    "RUN_tmp": host_admin.RUN_SCRIPTS["tmp"],
    "TUNING": host_admin.TUNING_SCRIPT,
    "TUNING_journal": host_admin.TUNING_ACTIONS["journal"][1],
    "TUNING_apt-cache": host_admin.TUNING_ACTIONS["apt-cache"][1],
    "TUNING_autoremove": host_admin.TUNING_ACTIONS["autoremove"][1],
    "ORPHAN_DELETE": host_admin.ORPHAN_DELETE_SCRIPT,
    "DEVICE": host_storage.DEVICE_SCRIPT,
    "MOVE": host_storage.MOVE_SCRIPT,
    "UNION_LIST": host_union.LIST_SCRIPT,
    "UNION_MOUNT": host_union.MOUNT_SCRIPT,
    "UNION_UNMOUNT": host_union.UNMOUNT_SCRIPT,
}
NOME_DO_SCRIPT = {v: k for k, v in SCRIPTS.items()}

ESTADO: dict = {}


def roda_falso(argv, *, timeout=30, **_):
    """Lugar de host_helper.run: registra o pedido e devolve a próxima resposta do caso."""
    n = len(host_admin.ENTER_HOST)
    assert argv[:n] == host_admin.ENTER_HOST and argv[n:n + 2] == ["sh", "-c"] and argv[n + 3] == "sh", argv
    script = argv[n + 2]
    ESTADO["chamadas"].append({"script": NOME_DO_SCRIPT.get(script, script), "args": argv[n + 4:], "timeout": timeout})
    resposta = ESTADO["host"].pop(0) if ESTADO["host"] else {"code": 0, "stdout": "", "stderr": ""}
    if resposta == "timeout":
        raise TimeoutError("falso")
    if resposta == "docker":
        raise docker.errors.DockerException("falso")
    return host_helper.Result(resposta["code"], resposta["stdout"], resposta["stderr"])


class ContainerSdk:
    def __init__(self, c):
        self.name = c["Names"][0].lstrip("/")
        self.labels = c.get("Labels") or {}


class Imagens:
    def prune(self, filters):
        ESTADO["podas"].append({"tipo": "imagens", "dangling": filters["dangling"]})
        if ESTADO["docker"].get("erro_poda"):
            raise docker.errors.DockerException("falso")
        return {"SpaceReclaimed": ESTADO["docker"].get("imagens", 0)}


class Api:
    def containers(self, all=False):
        if ESTADO["docker"].get("erro"):
            raise docker.errors.DockerException("falso")
        return ESTADO["docker"].get("containers", [])

    def prune_builds(self, all=False):
        ESTADO["podas"].append({"tipo": "build", "all": all})
        return {"SpaceReclaimed": ESTADO["docker"].get("build", 0)}


class Containers:
    def list(self, all=False):
        if ESTADO["docker"].get("erro"):
            raise docker.errors.DockerException("falso")
        return [ContainerSdk(c) for c in ESTADO["docker"].get("containers", [])]


class Cliente:
    api = Api()
    images = Imagens()
    containers = Containers()


def uso_falso(caminho):
    uso = ESTADO["usos"].get(caminho)
    if uso is None:
        raise OSError("sem acesso")
    return type("Uso", (), {"total": uso[0], "used": uso[1], "free": uso[0] - uso[1]})()


def confirma(request, password):
    if password != SENHA:
        raise HTTPException(status_code=403, detail="Senha incorreta.")
    return {"username": ATOR}


host_helper.run = roda_falso
docker.from_env = lambda **_: Cliente()
host_admin.on_record = lambda e: ESTADO["auditoria"].append([e["actor"], e["action"], e["status"]])
host_union.host_disks.host_volumes = lambda: ESTADO["volumes"]
host_union._smart_by_disk = lambda: {d["name"]: d for d in ESTADO["smart"]}
host_union.shutil.disk_usage = uso_falso
rotas._confirm_admin = confirma
rotas._require_admin = lambda request: {"username": ATOR}

app = FastAPI()
app.include_router(rotas.router)
cliente = TestClient(app, raise_server_exceptions=False)


def ok(stdout="", code=0, stderr=""):
    return {"code": code, "stdout": stdout, "stderr": stderr}


SERVICOS = (
    "cron.service loaded active running Regular background program processing daemon\n"
    "docker.service loaded active running Docker Application Container Engine\n"
    "falho.service loaded failed failed Serviço que caiu\n"
    "apt-daily.timer loaded failed failed Daily apt download activities\n"
)
AJUSTE = "journal=10\napt_cache=20\nautoremove=0\ntmp_old=0\nstacks=velho nextcloud komodo\nfailed=0\n"
CONTAINERS = [
    {"Names": ["/nextcloud"], "Labels": {"com.docker.compose.project": "nextcloud"}, "State": "running",
     "Mounts": [{"Type": "bind", "Source": "/mnt/velho/nextcloud"}]},
    {"Names": ["/jellyfin"], "Labels": {}, "State": "exited",
     "Mounts": [{"Type": "bind", "Source": "/mnt/velho/jellyfin/config"}]},
]
DISPOSITIVOS = "2049\t/srv/stacks\n2050\t/mnt/velho/jellyfin/config\n2050\t/mnt/velho/nextcloud\n"
VOLUMES = [
    {"mount": "/", "source": "/dev/sda1", "fs": "ext4", "disks": ["sda"], "read_only": False},
    {"mount": "/srv/disco1", "source": "/dev/sdb1", "fs": "ext4", "disks": ["sdb"], "read_only": False},
    {"mount": "/srv/disco2", "source": "/dev/sdc1", "fs": "xfs", "disks": ["sdc"], "read_only": False},
    {"mount": "/srv/disco3", "source": "/dev/sdc2", "fs": "ext4", "disks": ["sdc"], "read_only": False},
    {"mount": "/mnt/ntfs", "source": "/dev/sdd1", "fs": "ntfs3", "disks": ["sdd"], "read_only": True},
    {"mount": "/srv/sistema", "source": "/dev/sda2", "fs": "ext4", "disks": ["sda"], "read_only": False},
    {"mount": "/dados", "source": "/dev/sde1", "fs": "ext4", "disks": ["sde"], "read_only": False},
]
SMART = [
    {"name": "sdb", "state": "ok", "healthy": True, "reallocated": 3, "pending": 0, "uncorrectable": None, "temp_c": 38},
    {"name": "sdc", "state": "ok", "healthy": False, "reallocated": 0, "pending": 0, "uncorrectable": 0, "temp_c": 41},
    {"name": "sdd", "state": "standby", "healthy": None},
]
USOS = {"/srv/disco1": (1_000_000_000_000, 250_000_000_000), "/srv/disco2": (2_000_000_000_000, 1_500_000_000_000)}
UNIOES = "mergerfs=1\n/srv/a:/srv/b /srv/uniao fuse.mergerfs defaults,fsname=verticelab-union 0 0\n"

# nome, método, caminho, corpo, respostas do host, docker, extras (volumes, smart, usos)
CASOS = [
    ("nome ok", "PUT", "/api/host/hostname", {"hostname": "  Casa-Nova "}, [ok()], {}),
    ("nome inválido", "PUT", "/api/host/hostname", {"hostname": "-ruim"}, [], {}),
    ("nome longo", "PUT", "/api/host/hostname", {"hostname": "a" * 64}, [], {}),
    ("nome sem campo", "PUT", "/api/host/hostname", {}, [], {}),
    ("nome sem corpo", "PUT", "/api/host/hostname", None, [], {}),
    ("nome número", "PUT", "/api/host/hostname", {"hostname": 5}, [], {}),
    ("nome host falhou", "PUT", "/api/host/hostname", {"hostname": "casa"}, [ok(code=1, stderr="aviso\nhostnamectl: falhou\n")], {}),
    ("nome host sem stderr", "PUT", "/api/host/hostname", {"hostname": "casa"}, [ok(code=3)], {}),
    ("nome host prazo", "PUT", "/api/host/hostname", {"hostname": "casa"}, ["timeout"], {}),
    ("nome sem docker", "PUT", "/api/host/hostname", {"hostname": "casa"}, ["docker"], {}),
    ("fuso ok", "PUT", "/api/host/timezone", {"timezone": " America/Sao_Paulo "}, [ok()], {}),
    ("fuso inválido", "PUT", "/api/host/timezone", {"timezone": "../etc/passwd"}, [], {}),
    ("fuso não existe", "PUT", "/api/host/timezone", {"timezone": "Marte/Base"},
     [ok(code=64, stderr="Este fuso não existe no servidor. Exemplo: America/Sao_Paulo.\n")], {}),
    ("buscar atualizações", "POST", "/api/host/updates/check", None, [ok()], {}),
    ("instalar sem senha", "POST", "/api/host/updates/install", {}, [], {}),
    ("instalar senha errada", "POST", "/api/host/updates/install", {"password": "errada"}, [], {}),
    ("instalar ok", "POST", "/api/host/updates/install", {"password": SENHA}, [ok()], {}),
    ("instalar ocupado", "POST", "/api/host/updates/install", {"password": SENHA},
     [ok(code=75, stderr="Já existe uma atualização em andamento.\n")], {}),
    ("auto ligar", "PUT", "/api/host/updates/automatic", {"password": SENHA, "enabled": True}, [ok()], {}),
    ("auto desligar texto", "PUT", "/api/host/updates/automatic", {"password": SENHA, "enabled": "off"}, [ok()], {}),
    ("auto sem enabled", "PUT", "/api/host/updates/automatic", {"password": SENHA}, [], {}),
    ("auto enabled ruim", "PUT", "/api/host/updates/automatic", {"password": SENHA, "enabled": "talvez"}, [], {}),
    ("energia reiniciar", "POST", "/api/host/power", {"password": SENHA, "action": "restart"}, [ok()], {}),
    ("energia desligar", "POST", "/api/host/power", {"password": SENHA, "action": "shutdown"}, [ok()], {}),
    ("energia inválida", "POST", "/api/host/power", {"password": SENHA, "action": "dançar"}, [], {}),
    ("energia senha errada", "POST", "/api/host/power", {"password": "x", "action": "dançar"}, [], {}),
    ("reiniciar serviço ok", "POST", "/api/host/services/restart", {"password": SENHA, "service": "cron.service"},
     [ok(SERVICOS), ok()], {}),
    ("reiniciar serviço protegido", "POST", "/api/host/services/restart", {"password": SENHA, "service": "docker.service"},
     [ok(SERVICOS)], {}),
    ("reiniciar timer", "POST", "/api/host/services/restart", {"password": SENHA, "service": "apt-daily.timer"},
     [ok(SERVICOS)], {}),
    ("reiniciar lista falhou", "POST", "/api/host/services/restart", {"password": SENHA, "service": "cron.service"},
     [ok(code=1, stderr="sem systemd")], {}),
    ("docker limpar sem nome", "POST", "/api/host/docker/clean", {"password": SENHA}, [],
     {"imagens": 1_500_000, "build": 250_000_000}),
    ("docker limpar sem uso", "POST", "/api/host/docker/clean", {"password": SENHA, "unused_images": True}, [],
     {"imagens": 999, "build": 0}),
    ("docker limpar falhou", "POST", "/api/host/docker/clean", {"password": SENHA}, [], {"erro_poda": True}),
    ("limpeza journal", "POST", "/api/host/cleanup/run", {"password": SENHA, "item": "journal"},
     [ok("freed=123456789\n")], {}),
    ("limpeza apt negativo", "POST", "/api/host/cleanup/run", {"password": SENHA, "item": "apt"}, [ok("freed=-5\n")], {}),
    ("limpeza tmp sem saída", "POST", "/api/host/cleanup/run", {"password": SENHA, "item": "tmp"}, [ok("")], {}),
    ("limpeza docker", "POST", "/api/host/cleanup/run", {"password": SENHA, "item": "docker"}, [], {"imagens": 0, "build": 42}),
    ("limpeza desconhecida", "POST", "/api/host/cleanup/run", {"password": SENHA, "item": "tudo"}, [], {}),
    ("limpeza apt ocupada", "POST", "/api/host/cleanup/run", {"password": SENHA, "item": "apt"},
     [ok(code=75, stderr="Há uma atualização em andamento. Espere terminar.\n")], {}),
    ("ajuste journal", "POST", "/api/host/tuning/apply", {"password": SENHA, "id": "journal"}, [ok()], {}),
    ("ajuste autoremove", "POST", "/api/host/tuning/apply", {"password": SENHA, "id": "autoremove"}, [ok()], {}),
    ("ajuste desconhecido", "POST", "/api/host/tuning/apply", {"password": SENHA, "id": "tmp"}, [], {}),
    ("órfã apagar", "POST", "/api/host/orphans/delete", {"password": SENHA, "name": "velho"}, [ok(AJUSTE), ok()],
     {"containers": CONTAINERS}),
    ("órfã em uso", "POST", "/api/host/orphans/delete", {"password": SENHA, "name": "nextcloud"}, [ok(AJUSTE)],
     {"containers": CONTAINERS}),
    ("órfã reservada", "POST", "/api/host/orphans/delete", {"password": SENHA, "name": "komodo"}, [ok(AJUSTE)],
     {"containers": CONTAINERS}),
    ("órfã sem docker", "POST", "/api/host/orphans/delete", {"password": SENHA, "name": "velho"}, [ok(AJUSTE)],
     {"erro": True}),
    ("unificar ok", "POST", "/api/host/unify/apply", {"password": SENHA, "path": "/mnt/velho/jellyfin/config"},
     [ok(DISPOSITIVOS), ok()], {"containers": CONTAINERS}),
    ("unificar ocupada", "POST", "/api/host/unify/apply", {"password": SENHA, "path": "/mnt/velho/nextcloud"},
     [ok(DISPOSITIVOS)], {"containers": CONTAINERS}),
    ("unificar fora", "POST", "/api/host/unify/apply", {"password": SENHA, "path": "/srv/outra"},
     [ok(DISPOSITIVOS)], {"containers": CONTAINERS}),
    ("unificar sem stacks", "POST", "/api/host/unify/apply", {"password": SENHA, "path": "/mnt/velho/nextcloud"},
     [ok("2050\t/mnt/velho/nextcloud\n")], {"containers": CONTAINERS}),
    ("unificar sem docker", "POST", "/api/host/unify/apply", {"password": SENHA, "path": "/mnt/velho/nextcloud"},
     [], {"erro": True}),
    ("união plano bom", "POST", "/api/host/union/plan", {"branches": ["/srv/disco1", "/srv/disco2"], "target": "/srv/tudo"},
     [ok("mergerfs=1\n")], {}),
    ("união plano erros", "POST", "/api/host/union/plan",
     {"branches": ["/srv/disco2", "/srv/disco3", "/mnt/ntfs", "/srv/sistema", "/dados", "/srv/nada", "/srv/a"],
      "target": "/srv/disco2/sub"},
     [ok(UNIOES)], {}),
    ("união plano um volume", "POST", "/api/host/union/plan", {"branches": ["/srv/disco1"], "target": "/srv/disco1"},
     [ok("mergerfs=0\n")], {}),
    ("união plano destino ruim", "POST", "/api/host/union/plan", {"branches": [], "target": "/srv/../etc"}, [], {}),
    ("união plano destino fora", "POST", "/api/host/union/plan", {"branches": [], "target": "/etc/x"}, [], {}),
    ("união plano sem lista", "POST", "/api/host/union/plan", {"target": "/srv/x"}, [], {}),
    ("união plano lista ruim", "POST", "/api/host/union/plan", {"branches": "/srv/a", "target": "/srv/x"}, [], {}),
    ("união plano item ruim", "POST", "/api/host/union/plan", {"branches": ["/srv/a", 3], "target": "/srv/x"}, [], {}),
    ("união plano host falhou", "POST", "/api/host/union/plan", {"branches": ["/srv/disco1", "/srv/disco2"], "target": "/srv/tudo"},
     [ok(code=1, stderr="erro")], {}),
    ("união plano acento", "POST", "/api/host/union/plan", {"branches": ["/srv/disco1", "/srv/ção☃𝄞"], "target": "/srv/tudo"},
     [ok("mergerfs=1\n")], {}),
    ("união montar ok", "POST", "/api/host/union/mount",
     {"password": SENHA, "branches": ["/srv/disco1", "/srv/disco2"], "target": "/srv/tudo", "token": "d5a9a2e83af1a364"},
     [ok("mergerfs=1\n"), ok("União montada em /srv/tudo.\n")], {}),
    ("união montar token velho", "POST", "/api/host/union/mount",
     {"password": SENHA, "branches": ["/srv/disco1", "/srv/disco2"], "target": "/srv/tudo", "token": "velho"},
     [ok("mergerfs=1\n")], {}),
    ("união montar com erro", "POST", "/api/host/union/mount",
     {"password": SENHA, "branches": ["/srv/disco1"], "target": "/srv/tudo", "token": "x"}, [ok("mergerfs=1\n")], {}),
    ("união montar sem token", "POST", "/api/host/union/mount",
     {"password": SENHA, "branches": ["/srv/disco1"], "target": "/srv/tudo"}, [], {}),
    ("união montar vazio", "POST", "/api/host/union/mount", {}, [], {}),
    ("união desfazer ok", "POST", "/api/host/union/unmount", {"password": SENHA, "target": "/srv/uniao"},
     [ok("União desmontada. Os arquivos de cada disco ficaram como estavam.\n")], {}),
    ("união desfazer saída vazia", "POST", "/api/host/union/unmount", {"password": SENHA, "target": "/srv/uniao"}, [ok("  \n")], {}),
    ("união desfazer não é", "POST", "/api/host/union/unmount", {"password": SENHA, "target": "/srv/outra"},
     [ok(code=64, stderr="Este destino não é uma união do VerticeLab.\n")], {}),
    ("união desfazer destino ruim", "POST", "/api/host/union/unmount", {"password": SENHA, "target": "/home/x"}, [], {}),
]


def roda(nome, metodo, caminho, corpo, host, dock):
    # O token do plano bom vem do próprio Python: o caso "montar ok" usa o mesmo digest.
    ESTADO.update(chamadas=[], auditoria=[], podas=[], host=list(host), docker=dock,
                  volumes=VOLUMES, smart=SMART, usos=USOS)
    if corpo is None:
        resposta = cliente.request(metodo, caminho)
    else:
        resposta = cliente.request(metodo, caminho, json=corpo)
    try:
        corpo_resposta = resposta.json()
    except ValueError:
        corpo_resposta = resposta.text
    caso = {"nome": nome, "metodo": metodo, "caminho": caminho, "host": host, "docker": dock,
            "esperado": {"status": resposta.status_code, "corpo": corpo_resposta, "chamadas": ESTADO["chamadas"],
                         "podas": ESTADO["podas"], "auditoria": ESTADO["auditoria"]}}
    if corpo is not None:
        caso["corpo"] = corpo
    return caso


def main():
    token = host_union._digest(["/srv/disco1", "/srv/disco2"], "/srv/tudo")
    assert token == "d5a9a2e83af1a364", token
    casos = [roda(*c) for c in CASOS]
    host_admin.on_record = None
    host_admin.record("ação \"com\" aspas", "linha\nnova ☃", "aceito")
    linha = host_admin.AUDIT_FILE.read_text(encoding="utf-8").splitlines()[-1]
    saida = {
        "_nota": "Gerado por scripts/gera-fixture-host-escritas.py com as rotas reais do Python. Não editar à mão.",
        "senha": SENHA,
        "ator": ATOR,
        "scripts": SCRIPTS,
        "volumes": VOLUMES,
        "smart": SMART,
        "usos": {k: list(v) for k, v in USOS.items()},
        "linha_auditoria": linha,
        "casos": casos,
    }
    destino = os.path.join(RAIZ, "tests", "fixtures", "host_escritas_casos.json")
    with open(destino, "w", encoding="utf-8") as fh:
        json.dump(saida, fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    print(f"{len(casos)} casos em {destino}")


if __name__ == "__main__":
    main()
