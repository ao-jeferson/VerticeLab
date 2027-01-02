"""Onde cada app guarda os dados, lido do que os containers montam de verdade.

App aqui é o projeto do Compose ou, sem projeto, o nome do container. Uma pasta usada por
vários containers do mesmo app aparece uma vez só.
"""
from __future__ import annotations


from __future__ import annotations
import hashlib
import re

import host_helper
from disk_usage import SHARED_ROOTS, SYSTEM_PREFIXES

PLATFORM_PROJECT = "verticelab"
ANONYMOUS_RE = re.compile(r"[0-9a-f]{64}")

# Alterações normais na camada do container, que não são dados do app.
NOISE_ROOTS = ("/tmp", "/run", "/var/run", "/var/tmp", "/var/log", "/var/cache", "/var/lib/apt", "/var/lib/dpkg",
               "/dev", "/proc", "/sys", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot")
NOISE_PARTS = {".cache", "cache", ".npm", "__pycache__", "log", "logs", "tmp", "temp", ".pm2"}
NOISE_NAMES = re.compile(r".*\.(pid|sock|lock|pyc|log)|\.(bash|ash|python|psql)_history|\.wget-hsts")
DIR_BIT = 1 << 31  # os.ModeDir do Go, no stat que o Docker devolve


def app_of(container: dict) -> str:
    return (container.get("Labels") or {}).get("com.docker.compose.project") or container["Names"][0].lstrip("/")


def service_of(container: dict) -> str:
    return (container.get("Labels") or {}).get("com.docker.compose.service") or container["Names"][0].lstrip("/")


def pinned(app: str, containers: list[dict]) -> list[str]:
    """Serviços presos a uma imagem exata, pelo digest: publicar de novo não traz versão nova."""
    return sorted({service_of(c) for c in by_app(containers).get(app, []) if "@sha256:" in (c.get("Image") or "")})


def _is_helper(container: dict) -> bool:
    return host_helper.LABEL in (container.get("Labels") or {})


def by_app(containers: list[dict]) -> dict[str, list[dict]]:
    """Containers de cada app. A plataforma e os auxiliares ficam de fora."""
    apps: dict[str, list[dict]] = {}
    for c in containers:
        if not _is_helper(c) and app_of(c) != PLATFORM_PROJECT:
            apps.setdefault(app_of(c), []).append(c)
    return apps


def _sources(container: dict) -> list[tuple[str, dict]]:
    """Caminho no host e montagem de cada pasta ou volume de dados do container."""
    found = []
    for mount in container.get("Mounts") or []:
        path = (mount.get("Source") or "").rstrip("/") or "/"
        if mount.get("Type") not in ("bind", "volume") or not path.startswith("/"):
            continue
        if path in SHARED_ROOTS or f"{path}/".startswith(SYSTEM_PREFIXES):
            continue
        found.append((path, mount))
    return found


def _inside(path: str, root: str) -> bool:
    return path == root or path.startswith(f"{root}/")


def _overlap(a: str, b: str) -> bool:
    return _inside(a, b) or _inside(b, a)


def folders(app: str, containers: list[dict]) -> list[dict]:
    """Pastas e volumes do app. Uma pasta dentro de outra do mesmo app entra só pela de fora."""
    apps = by_app(containers)
    found: dict[str, dict] = {}
    for c in apps.get(app, []):
        for path, mount in _sources(c):
            volume = mount["Type"] == "volume"
            item = found.setdefault(path, {
                "key": hashlib.sha256(path.encode()).hexdigest()[:12],
                "kind": mount["Type"],
                "source": mount.get("Name") if volume else path,
                "path": path,
                "anonymous": volume and bool(ANONYMOUS_RE.fullmatch(mount.get("Name") or "")),
                "read_only": True,
                "uses": [],
            })
            item["uses"].append({"service": service_of(c), "dest": mount.get("Destination", "")})
            item["read_only"] = item["read_only"] and not mount.get("RW", True)
    roots: list[dict] = []
    for path in sorted(found):
        outer = next((r for r in roots if _inside(path, r["path"])), None)
        if outer is None:
            roots.append(found[path])
        else:
            outer["read_only"] = outer["read_only"] and found[path]["read_only"]
    for item in roots:
        item["shared_with"] = sorted({
            other for other, members in apps.items() if other != app
            for c in members for path, _ in _sources(c) if _overlap(path, item["path"])
        })
    return roots


def to_pause(app: str, paths: list[str], containers: list[dict]) -> list[dict]:
    """Containers em execução que precisam parar para a cópia sair inteira, na ordem de subir.

    São os do app, os de outros apps que gravam nas mesmas pastas e os que usam a rede de um deles.
    """
    pool = [c for members in by_app(containers).values() for c in members if c.get("State") in ("running", "restarting")]
    chosen = {
        c["Id"]: c for c in pool
        if app_of(c) == app
        or any(m.get("RW", True) and any(_overlap(path, p) for p in paths) for path, m in _sources(c))
    }
    while True:
        linked = [c for c in pool if c["Id"] not in chosen and _network_owner(c, list(chosen.values()))]
        if not linked:
            break
        chosen.update({c["Id"]: c for c in linked})
    return _start_order(list(chosen.values()))


def _network_owner(container: dict, others: list[dict]) -> dict | None:
    mode = (container.get("HostConfig") or {}).get("NetworkMode") or ""
    if not mode.startswith("container:"):
        return None
    target = mode.split(":", 1)[1]
    return next((o for o in others if o["Id"] == target or f"/{target}" in o["Names"]), None)


def _start_order(containers: list[dict]) -> list[dict]:
    """Quem é dependência sobe antes: depends_on do Compose e rede de outro container."""
    ordered: list[dict] = []
    visiting: set[str] = set()

    def visit(c: dict) -> None:
        if c["Id"] in visiting:
            return
        visiting.add(c["Id"])
        depends = (c.get("Labels") or {}).get("com.docker.compose.depends_on") or ""
        needed = {d.split(":")[0] for d in depends.split(",") if d}
        for other in containers:
            if app_of(other) == app_of(c) and service_of(other) in needed:
                visit(other)
        owner = _network_owner(c, containers)
        if owner:
            visit(owner)
        ordered.append(c)

    for c in containers:
        visit(c)
    return ordered


def layer_files(changes: list[dict], mounts: list[str]) -> list[str]:
    """Caminhos gravados na camada do container que parecem dados do app."""
    paths = {c["Path"] for c in changes if c.get("Kind") in (0, 1)}
    parents = {p.rsplit("/", 1)[0] for p in paths}
    kept = []
    for path in sorted(paths - parents):
        parts = path.strip("/").split("/")
        if any(_inside(path, root) for root in NOISE_ROOTS) or any(_overlap(path, m) for m in mounts):
            continue
        if NOISE_PARTS & {p.lower() for p in parts} or NOISE_NAMES.fullmatch(parts[-1]):
            continue
        kept.append(path)
    return kept


def unsafe_paths(client, app: str, containers: list[dict]) -> list[dict]:
    """Dados do app gravados dentro do container, fora de qualquer pasta: somem quando ele é recriado."""
    found = []
    for c in by_app(containers).get(app, []):
        changes = client.api.diff(c["Id"]) or []
        mounts = [m.get("Destination", "") for m in c.get("Mounts") or []]
        # Poucos bastam para avisar. O stat separa arquivo de pasta criada como ponto de montagem.
        files = [p for p in layer_files(changes, mounts)[:30] if _is_file(client, c["Id"], p)]
        if files:
            found.append({"service": service_of(c), "files": files[:5]})
    return found


def _is_file(client, container_id: str, path: str) -> bool:
    try:
        stream, stat = client.api.get_archive(container_id, path)
    except Exception:
        return False  # Sumiu entre a listagem e a leitura.
    stream.close()
    return not stat.get("mode", 0) & DIR_BIT


def match(saved: list[dict], current: list[dict]) -> tuple[list[tuple[dict, dict]], list[dict]]:
    """Casa as pastas de um backup com as que o app usa agora. Devolve os pares e as que não têm destino.

    Vale o mesmo caminho dentro do serviço. Se ele mudou, vale a mesma pasta do servidor.
    """
    pairs, missing, taken = [], [], set()
    for old in saved:
        uses = {(u["service"], u["dest"]) for u in old["uses"]}
        options = [f for f in current if f["key"] not in taken]
        target = next((f for f in options if uses & {(u["service"], u["dest"]) for u in f["uses"]}), None) \
            or next((f for f in options if (f["kind"], f["source"]) == (old["kind"], old["source"])), None)
        if target:
            taken.add(target["key"])
            pairs.append((old, target))
        else:
            missing.append(old)
    return pairs, missing
