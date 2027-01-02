"""O que ocupa o disco, por app: soma as pastas e os volumes que os containers montam.

Somar pastas lê todos os arquivos. Por isso só acontece a pedido, uma pasta por vez, com
prioridade mínima e prazo por pasta. O auxiliar vê o disco do host somente para leitura.
"""
from __future__ import annotations


from __future__ import annotations
import threading
import time

import docker

import host_helper

FOLDER_TIMEOUT = 300

# Pastas que um app monta para enxergar o servidor ou outros apps: não são dados dele.
SHARED_ROOTS = {
    "/", "/home", "/mnt", "/media", "/opt", "/root", "/srv", "/srv/stacks", "/var", "/var/lib", "/var/log",
    "/var/lib/docker", "/var/lib/docker/volumes",
}
SYSTEM_PREFIXES = ("/proc/", "/sys/", "/dev/", "/run/", "/var/run/", "/etc/", "/usr/", "/boot/", "/tmp/")

_lock = threading.Lock()
_state: dict = {"running": False, "done": 0, "total": 0, "finished_at": None, "error": "", "apps": []}


def folders(containers: list[dict]) -> dict[str, set[str]]:
    """Pasta do host -> apps que a usam. Uma pasta dentro de outra conta só na de fora."""
    owners: dict[str, set[str]] = {}
    for c in containers:
        labels = c.get("Labels") or {}
        app = labels.get("com.docker.compose.project") or c["Names"][0].lstrip("/")
        for mount in c.get("Mounts") or []:
            source = (mount.get("Source") or "").rstrip("/") or "/"
            if mount.get("Type") not in ("bind", "volume") or not source.startswith("/"):
                continue
            if source in SHARED_ROOTS or f"{source}/".startswith(SYSTEM_PREFIXES):
                continue
            owners.setdefault(source, set()).add(app)
    roots: dict[str, set[str]] = {}
    for path in sorted(owners):
        outer = next((root for root in roots if path.startswith(f"{root}/")), None)
        roots.setdefault(outer or path, set()).update(owners[path])
    return roots


def measure(path: str) -> int | None:
    """Bytes ocupados pela pasta, sem entrar em outros sistemas de arquivos. None se não deu para somar."""
    try:
        result = host_helper.run(
            ["nice", "-n", "19", "ionice", "-c", "3", "du", "-sx", "--block-size=1", "--", f"/host{path}"],
            timeout=FOLDER_TIMEOUT,
            cap_add=("DAC_READ_SEARCH",),
            volumes={"/": {"bind": "/host", "mode": "ro"}},
        )
    except TimeoutError:
        return None
    # Um arquivo que some durante a leitura dá código 1, mas a soma sai do mesmo jeito.
    first = result.stdout.split("\t", 1)[0]
    return int(first) if first.isdigit() else None


TOP_FILES = 20
# Lista só o caminho e o tamanho, do maior para o menor. Não lê nem altera nada dentro da pasta.
TOP_SCRIPT = r'find "/host$1" -xdev -type f -printf "%s\t%p\n" 2>/dev/null | sort -rn | head -n "$2"; exit 0'


def known(path: str) -> bool:
    """Só pastas da última soma completa podem ser listadas: o pedido não escolhe caminhos livres no host."""
    return any(f["path"] == path for entry in _state["apps"] for f in entry["folders"])


def top_files(path: str, count: int = TOP_FILES) -> list[dict]:
    """Os maiores arquivos da pasta. Levanta TimeoutError no prazo e ValueError se a pasta não foi somada."""
    if not known(path):
        raise ValueError("Esta pasta não está na última soma. Some por app de novo e tente.")
    result = host_helper.run(
        ["nice", "-n", "19", "ionice", "-c", "3", "sh", "-c", TOP_SCRIPT, "sh", path, str(count)],
        timeout=FOLDER_TIMEOUT,
        cap_add=("DAC_READ_SEARCH",),
        volumes={"/": {"bind": "/host", "mode": "ro"}},
    )
    files = []
    for line in result.stdout.splitlines():
        size, sep, full = line.partition("\t")
        if sep and size.isdigit():
            files.append({"path": full.removeprefix("/host"), "size": int(size)})
    return files


def _scan(roots: dict[str, set[str]]) -> None:
    apps: dict[tuple[str, ...], dict] = {}
    error = ""
    try:
        for path, users in roots.items():
            entry = apps.setdefault(tuple(sorted(users)), {"apps": sorted(users), "size": 0, "folders": []})
            size = measure(path)
            entry["size"] += size or 0
            entry["folders"].append({"path": path, "size": size})
            _state["done"] += 1
        for entry in apps.values():
            entry["folders"].sort(key=lambda f: -(f["size"] or 0))
        _state["apps"] = sorted(apps.values(), key=lambda e: -e["size"])
        _state["finished_at"] = int(time.time())
    except Exception as exc:
        print(f"[espaço] cálculo falhou: {type(exc).__name__}: {exc}", flush=True)
        error = "Não foi possível somar as pastas. Veja os logs do verticelab-ui."
    _state.update(running=False, error=error)


def start() -> None:
    """Começa a soma em segundo plano. Se já houver uma em andamento, ela continua."""
    with _lock:
        if _state["running"]:
            return
        roots = folders(docker.from_env().api.containers(all=True))
        _state.update(running=True, done=0, total=len(roots), error="")
        threading.Thread(target=_scan, args=(roots,), daemon=True).start()


def view() -> dict:
    return dict(_state)
