"""Chamadas ao Kopia, em container auxiliar com a imagem do Kopia já instalado.

O servidor do Kopia da plataforma continua como está: só vê /srv/stacks, somente leitura.
Aqui cada comando monta apenas as pastas do app e a do repositório, e o container some ao
terminar. O repositório é um diretório próprio, com configuração separada da do servidor.
"""

from __future__ import annotations
import hashlib
import json
import re

import docker
from docker.types import Mount

import host_helper

CONTAINER = "verticelab-kopia"
CONFIG_DIR = "/srv/stacks/kopia/config"
DEFAULT_LOCATION = "/srv/backups"
REPO_SUBDIR = "verticelab"
IDENTITY = ["--override-hostname=verticelab", "--override-username=painel"]
CACHE = ["--content-cache-size-mb=100", "--metadata-cache-size-mb=200"]
RETENTION = ["--keep-latest=5", "--keep-hourly=0", "--keep-daily=7", "--keep-weekly=4", "--keep-monthly=3", "--keep-annual=0"]

SHORT = 300
LONG = 12 * 3600


class KopiaError(RuntimeError):
    pass


def bind(source: str, target: str, read_only: bool = False) -> Mount:
    return Mount(target, source, type="bind", read_only=read_only)


def folder_mount(folder: dict, target: str, read_only: bool) -> Mount:
    # Volume vai pelo nome: assim o Docker monta também os que ficam em rede.
    if folder["kind"] == "volume":
        return Mount(target, folder["source"], type="volume", read_only=read_only, no_copy=True)
    return bind(folder["source"], target, read_only)


def _reason(text: str) -> str:
    """Última linha útil da saída, com os casos comuns explicados."""
    low = text.lower()
    if "no space left on device" in low:
        return "o disco de destino ficou sem espaço"
    if "invalid repository password" in low or "invalid password" in low:
        return "a chave de recuperação não abre este repositório"
    if "not initialized" in low or "cannot access storage path" in low:
        return "não há backups no destino. Se ele fica em outro disco, confira se o disco está montado"
    if "bind source path does not exist" in low:
        return "a pasta de destino não existe no servidor. Se ela fica em outro disco, confira se o disco está montado"
    lines = [line.strip() for line in re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines() if line.strip()]
    errors = [line for line in lines if re.search(r"error|unable|failed|denied", line, re.IGNORECASE)]
    return ((errors or lines or ["o Kopia não informou o motivo"])[-1])[-300:]


class Repository:
    def __init__(self, location: str, password: str):
        self.location = location
        self._password = password
        # Uma configuração e um cache por destino: o Kopia guarda neles dados do repositório.
        self._name = f"verticelab-{hashlib.sha256(location.encode()).hexdigest()[:8]}"

    def _run(self, args: list[str], *, mounts=(), caps=(), timeout: float = SHORT, check: bool = True):
        try:
            result = host_helper.run(
                ["/bin/kopia", f"--config-file=/app/config/{self._name}.config", *args],
                image_of=CONTAINER,
                timeout=timeout,
                cap_add=("DAC_OVERRIDE", *caps),
                environment={
                    "KOPIA_PASSWORD": self._password,
                    "KOPIA_LOG_DIR": "/tmp/log",
                    "KOPIA_CACHE_DIRECTORY": f"/app/config/{self._name}-cache",
                    "KOPIA_CHECK_FOR_UPDATES": "false",
                },
                volumes={CONFIG_DIR: {"bind": "/app/config", "mode": "rw"}},
                mounts=[bind(self.location, "/repo"), *mounts],
                # O Kopia grava um arquivo provisório ao lado da pasta que restaura.
                tmpfs={"/tmp": "", "/apps": ""},
            )
        except docker.errors.NotFound as exc:
            raise KopiaError("o Kopia não está instalado neste servidor") from exc
        except docker.errors.DockerException as exc:
            raise KopiaError(_reason(str(exc))) from exc
        except TimeoutError as exc:
            raise KopiaError("o Kopia passou do tempo limite") from exc
        if result.code != 0 and "repository is not connected" in result.stderr and args[0] != "repository":
            # A configuração sumiu, por exemplo com o servidor reinstalado: liga de novo e repete.
            self.connect()
            return self._run(args, mounts=mounts, caps=caps, timeout=timeout, check=check)
        if check and result.code != 0:
            raise KopiaError(_reason(result.stderr or result.stdout))
        return result

    def _storage(self) -> list[str]:
        return ["filesystem", f"--path=/repo/{REPO_SUBDIR}", *IDENTITY, *CACHE]

    def connect(self) -> None:
        self._run(["repository", "connect", *self._storage()])

    def create(self) -> None:
        self._run(["repository", "create", *self._storage()])
        # Os backups guardam tudo que está na pasta: nada é pulado por parecer cache.
        self._run(["policy", "set", "--global", *RETENTION, "--compression=zstd-fastest", "--ignore-cache-dirs=false"])

    def sync_to(self, target: str) -> None:
        """Copia o repositório inteiro para outra pasta, por exemplo um disco externo. Não apaga nada no destino:
        o que sair daqui depois continua lá, como cópia extra."""
        self._run(
            ["repository", "sync-to", "filesystem", "--path=/mirror"],
            mounts=[bind(target, "/mirror")],
            timeout=LONG,
        )

    def available(self) -> int:
        """Bytes livres no destino. Precisa de connect ou create antes."""
        status = json.loads(self._run(["repository", "status", "--json"]).stdout)
        return int((status.get("volume") or {}).get("available") or 0)

    def snapshot(self, app: str, folders: list[dict], tags: dict[str, str], description: str) -> dict:
        """Copia as pastas para um snapshot só. Um snapshot com erro de leitura é apagado."""
        result = self._run(
            ["snapshot", "create", f"/apps/{app}", "--json", "--no-progress", f"--description={description}",
             *(f"--tags={k}:{v}" for k, v in {"app": app, **tags}.items())],
            mounts=[folder_mount(f, f"/apps/{app}/{f['key']}", True) for f in folders],
            timeout=LONG, check=False,
        )
        made = _first_json(result.stdout)
        failed = ((made.get("rootEntry") or {}).get("summ") or {}).get("numFailed") or 0
        if result.code != 0 or failed or not made.get("id"):
            if made.get("id"):
                self.delete(made["id"])
            raise KopiaError(_reason(result.stderr or f"error: {failed} arquivos não puderam ser lidos"))
        return _entry(made)

    def snapshots(self, app: str = "") -> list[dict]:
        """Backups guardados, do mais novo para o mais antigo."""
        args = ["snapshot", "list", "--all", "--json", *([f"--tags=app:{app}"] if app else [])]
        raw = json.loads(self._run(args).stdout or "[]") or []
        found = [_entry(s) for s in raw if not s.get("incomplete")]
        return sorted(found, key=lambda s: s["at"], reverse=True)

    def verify(self, snapshot_id: str, percent: int) -> None:
        """Confere se o snapshot está inteiro no repositório. Com 100, lê todos os arquivos."""
        self._run(["snapshot", "verify", snapshot_id, f"--verify-files-percent={percent}"], timeout=LONG)

    def delete(self, snapshot_id: str) -> None:
        self._run(["snapshot", "delete", snapshot_id, "--delete"])

    def restore(self, root: str, pairs: list[tuple[dict, dict]]) -> None:
        """Deixa cada pasta igual à do backup, inclusive apagando o que não estava nele."""
        for saved, target in pairs:
            place = f"/apps/restaurar/{target['key']}"
            self._run(
                ["restore", f"{root}/{saved['key']}", place, "--delete-extra", "--no-progress"],
                mounts=[folder_mount(target, place, False)],
                caps=("CHOWN", "FOWNER", "FSETID", "MKNOD"),
                timeout=LONG,
            )


def _first_json(text: str) -> dict:
    for line in text.splitlines():
        if line.startswith("{"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {}


def _entry(raw: dict) -> dict:
    root = raw.get("rootEntry") or {}
    try:
        info = json.loads(raw.get("description") or "{}")
    except json.JSONDecodeError:
        info = {}
    tags = {k.removeprefix("tag:"): v for k, v in (raw.get("tags") or {}).items()}
    return {
        "id": raw["id"],
        "root": root.get("obj", ""),
        "at": raw.get("startTime", ""),
        "size": (root.get("summ") or {}).get("size", 0),
        "files": (root.get("summ") or {}).get("files", 0),
        "tags": tags,
        "info": info if isinstance(info, dict) else {},
    }
