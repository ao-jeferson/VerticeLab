"""Metadados das pastas de app e unificação de discos, sobre host_admin (mesmo auxiliar, mesmos registros).

Só lê, exceto unify_apply: move uma pasta de outro disco para /srv/stacks. Move só o que a
pré-visualização mostra, com senha, e nunca enquanto um container roda com essa pasta montada.
"""
from __future__ import annotations


from __future__ import annotations
import re

import docker

import disk_usage
import host_admin

TARGET = "/srv/stacks"
SAFE_PATH_RE = re.compile(r"/[A-Za-z0-9._/-]{1,300}")

# Uma linha por pasta de app: nome, dono:grupo, permissões octais, mtime (segundos) e tamanho em bytes.
META_SCRIPT = r"""
for d in /srv/stacks/*/; do
  [ -d "$d" ] || continue
  printf '%s\t%s\t%s\t%s\t%s\n' "$(basename "$d")" "$(stat -c '%U:%G' "$d")" "$(stat -c '%a' "$d")" "$(stat -c '%Y' "$d")" "$(du -sx -B1 "$d" 2>/dev/null | cut -f1)"
done
exit 0
"""

# Device de cada caminho, para saber se a pasta está em outro disco.
DEVICE_SCRIPT = 'stat -c "%d\t%n" /srv/stacks "$@" 2>/dev/null; exit 0'

MOVE_SCRIPT = """
case "$1" in /srv/*|/var/*|/home/*|/mnt/*|/media/*|/opt/*) ;; *) echo "Caminho fora da lista." >&2; exit 64;; esac
[ -e "$2" ] && { echo "Já existe $2 no destino." >&2; exit 64; }
exec mv -- "$1" "$2"
"""


def metadata() -> list[dict]:
    items = []
    for line in host_admin._on_host(META_SCRIPT, timeout=600).splitlines():
        parts = line.split("\t")
        if len(parts) != 5:
            continue
        name, owner, perms, mtime, size = parts
        items.append({
            "name": name,
            "owner": owner,
            "perms": perms,
            "modified": int(mtime) if mtime.isdigit() else None,
            "size": int(size) if size.isdigit() else None,
        })
    return sorted(items, key=lambda i: i["name"])


def _busy_paths(containers: list[dict]) -> set[str]:
    """Pastas no host montadas por container em execução."""
    busy = set()
    for c in containers:
        if c.get("State") != "running":
            continue
        for mount in c.get("Mounts") or []:
            if mount.get("Type") == "bind" and (mount.get("Source") or "").startswith("/"):
                busy.add(mount["Source"].rstrip("/"))
    return busy


def unify_plan() -> dict:
    """Pastas de app em outro disco que sairiam para /srv/stacks. Cada item diz se um container roda com ela."""
    containers = docker.from_env(timeout=60).api.containers(all=True)
    owners = disk_usage.folders(containers)
    roots = [p for p in owners if SAFE_PATH_RE.fullmatch(p)]
    devices = {}
    for line in host_admin._on_host(DEVICE_SCRIPT, *roots, timeout=120).splitlines():
        dev, sep, path = line.partition("\t")
        if sep:
            devices[path] = dev
    target_dev = devices.get(TARGET)
    if target_dev is None:
        return {"target": TARGET, "items": [], "error": "/srv/stacks não existe no servidor."}
    busy = _busy_paths(containers)
    items = []
    for path in roots:
        if path == TARGET or path.startswith(f"{TARGET}/") or path not in devices or devices[path] == target_dev:
            continue
        name = path.rstrip("/").rsplit("/", 1)[-1]
        items.append({
            "path": path,
            "target": f"{TARGET}/{name}",
            "busy": any(b == path or b.startswith(f"{path}/") for b in busy),
            "apps": sorted(owners[path]),
        })
    return {"target": TARGET, "items": items}


def unify_apply(actor: str, path: str) -> None:
    plan = unify_plan()
    item = next((i for i in plan["items"] if i["path"] == path), None)
    if item is None:
        raise ValueError("Esta pasta não está na pré-visualização. Atualize e tente de novo.")
    if item["busy"]:
        raise ValueError("Um container está rodando com esta pasta. Pare o app antes de mover.")
    host_admin._act(actor, f"mover {path} para {item['target']}", MOVE_SCRIPT, path, item["target"], timeout=3600)
