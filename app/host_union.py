"""Unir volumes separados em uma só pasta com mergerfs, sem formatar nem apagar nada.

Cada volume continua no próprio disco, com os arquivos que já tem. O mergerfs só junta
os pontos de montagem sob um destino novo. O único privilégio novo é montar e desmontar
essa união, e só por estes dois comandos fixos, executados no host pelo host_admin.
Nada aqui formata disco, apaga arquivo ou toca em volume de app.
"""
from __future__ import annotations


from __future__ import annotations
import hashlib
import json
import re
import shutil

import host_admin
import host_disks

ALLOWED_ROOTS = ("/srv/", "/mnt/")
BRANCH_FS = {"ext2", "ext3", "ext4", "xfs", "btrfs"}
MAX_BRANCHES = 8
PATH_RE = re.compile(r"/(srv|mnt)/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*")
MARKER = "fsname=verticelab-union"
MOUNT_OPTIONS = f"defaults,allow_other,category.create=mfs,moveonenospc=true,{MARKER}"

# Fixos. Os argumentos chegam como $1 e seguintes, já validados em Python.
MOUNT_SCRIPT = f"""
set -e
target="$1"; shift
case "$target" in /srv/*|/mnt/*) ;; *) echo "Destino fora de /srv e /mnt." >&2; exit 64;; esac
if ! command -v mergerfs >/dev/null 2>&1; then
  echo "O mergerfs não está instalado no servidor. Instale pelo apt e tente de novo." >&2; exit 64
fi
if mountpoint -q "$target"; then echo "O destino já está montado." >&2; exit 64; fi
if grep -qF " $target fuse.mergerfs " /etc/fstab; then echo "Já existe uma união neste destino." >&2; exit 64; fi
src=$(IFS=:; echo "$*")
mkdir -p "$target"
mount -t fuse.mergerfs -o {MOUNT_OPTIONS} "$src" "$target"
printf '%s %s fuse.mergerfs {MOUNT_OPTIONS} 0 0\\n' "$src" "$target" >> /etc/fstab
echo "União montada em $target."
"""

UNMOUNT_SCRIPT = f"""
set -e
target="$1"
case "$target" in /srv/*|/mnt/*) ;; *) echo "Destino fora de /srv e /mnt." >&2; exit 64;; esac
if ! grep -qF " $target fuse.mergerfs " /etc/fstab || ! grep -qF "{MARKER}" /etc/fstab; then
  echo "Este destino não é uma união do VerticeLab." >&2; exit 64
fi
if mountpoint -q "$target"; then umount "$target"; fi
sed -i "\\|^[^#]* $target fuse.mergerfs .*{MARKER}|d" /etc/fstab
echo "União desmontada. Os arquivos de cada disco ficaram como estavam."
"""

LIST_SCRIPT = f"""
if command -v mergerfs >/dev/null 2>&1; then echo "mergerfs=1"; else echo "mergerfs=0"; fi
grep -F "{MARKER}" /etc/fstab 2>/dev/null || true
"""


def _usage(volume: dict) -> dict:
    """Tamanho e uso do volume. host_volumes() não traz isso; lê do sistema de arquivos quando falta."""
    if all(k in volume for k in ("total_gb", "used_gb", "percent")):
        return volume
    try:
        du = shutil.disk_usage(volume["mount"])
    except OSError:
        return {**volume, "total_gb": None, "used_gb": None, "percent": None}
    total = du.total / 1e9
    return {**volume, "total_gb": round(total, 1), "used_gb": round(du.used / 1e9, 1),
            "percent": round(du.used * 100 / du.total, 1) if du.total else None}


def _valid_target(target: str) -> str:
    if not PATH_RE.fullmatch(target or "") or any(part in (".", "..") for part in target.split("/")):
        raise ValueError("Destino inválido. Use um caminho como /srv/dados, só com letras, números, ponto, traço e barra.")
    return target


def _under(path: str, root: str) -> bool:
    return path == root.rstrip("/") or path.startswith(root)


def _digest(branches: list[str], target: str) -> str:
    return hashlib.sha256(json.dumps([sorted(branches), target]).encode()).hexdigest()[:16]


def _smart_by_disk() -> dict[str, dict]:
    _, disks = host_disks.smart_latest(max_age=600)
    return {d["name"]: d for d in disks}


def plan(branches: list[str], target: str, unions: list[dict] | None = None) -> dict:
    """Confere os volumes e o destino. Não monta nada; devolve avisos e o comando exato."""
    target = _valid_target(target)
    errors, warnings = [], []
    volumes = {v["mount"]: v for v in host_disks.host_volumes()}
    smart = _smart_by_disk()
    unions = unions or []
    in_union = {src for u in unions for src in u["sources"]}
    system_disks = set((volumes.get("/") or {}).get("disks", []))
    if len(branches) < 2:
        errors.append("Escolha pelo menos dois volumes para unir.")
    if len(branches) > MAX_BRANCHES:
        errors.append(f"No máximo {MAX_BRANCHES} volumes por união.")
    seen_disks: dict[str, str] = {}
    rows = []
    for mount in branches:
        volume = volumes.get(mount)
        if volume is None:
            errors.append(f"{mount} não é um volume montado no servidor.")
            continue
        if volume["fs"] not in BRANCH_FS:
            errors.append(f"{mount} usa {volume['fs']}, que o utilitário não une.")
        if volume["read_only"]:
            errors.append(f"{mount} está somente leitura.")
        if mount in in_union:
            errors.append(f"{mount} já faz parte de outra união. Desfaça a união antes de usar o volume de novo.")
        if system_disks.intersection(volume["disks"]):
            errors.append(f"{mount} está no disco do sistema. Esse disco nunca entra numa união.")
        if not any(_under(mount, root) for root in ALLOWED_ROOTS):
            errors.append(f"{mount} precisa estar em /srv ou /mnt.")
        if _under(target, mount) or _under(mount, target):
            errors.append(f"{mount} e o destino se sobrepõem.")
        for disk in volume["disks"]:
            if disk in seen_disks and seen_disks[disk] != mount:
                errors.append(f"{mount} e {seen_disks[disk]} estão no mesmo disco ({disk}).")
            seen_disks.setdefault(disk, mount)
        disk_smart = [smart[d] for d in volume["disks"] if d in smart]
        for d in disk_smart:
            if d.get("state") != "ok":
                continue
            bad = {k: d.get(k) for k in ("reallocated", "pending", "uncorrectable") if (d.get(k) or 0) > 0}
            if bad or d.get("healthy") is False:
                detail = ", ".join(f"{k} {v}" for k, v in bad.items()) or "SMART reprovado"
                warnings.append(f"{d['name']} ({mount}) tem sinais de falha: {detail}. Um disco que falha leva os arquivos dele junto.")
        u = _usage(volume)
        rows.append({
            "mount": mount, "fs": volume["fs"], "disks": volume["disks"], "total_gb": u["total_gb"],
            "used_gb": u["used_gb"], "percent": u["percent"],
            "smart": [{"name": d["name"], "state": d.get("state"), "healthy": d.get("healthy"),
                       "reallocated": d.get("reallocated"), "pending": d.get("pending"),
                       "uncorrectable": d.get("uncorrectable"), "temp_c": d.get("temp_c")} for d in disk_smart],
        })
    if target in volumes:
        errors.append("O destino já é um ponto de montagem.")
    if any(m["mount"] == target for m in rows):
        errors.append("O destino não pode ser um dos volumes.")
    if not errors:
        warnings.insert(0, "Nada é formatado nem apagado. Os arquivos continuam em cada disco.")
        warnings.append("Sem redundância: se um disco falhar, só os arquivos que estavam nele se perdem. Tenha backup no Kopia antes.")
        warnings.append("Arquivos novos vão para o volume com mais espaço livre.")
    srcs = ":".join(branches)
    return {
        "target": target,
        "branches": rows,
        "warnings": warnings,
        "errors": errors,
        "can_apply": not errors,
        "token": _digest(branches, target),
        "command": f"mount -t fuse.mergerfs -o {MOUNT_OPTIONS} '{srcs}' {target}",
    }


def state() -> dict:
    lines = host_admin._on_host(LIST_SCRIPT).splitlines()
    available = bool(lines) and lines[0] == "mergerfs=1"
    unions = []
    for line in lines[1:]:
        parts = line.split()
        if len(parts) >= 2 and MARKER in line:
            unions.append({"sources": parts[0].split(":"), "target": parts[1]})
    return {"mergerfs_installed": available, "unions": unions}


def mount(actor: str, branches: list[str], target: str, token: str) -> str:
    result = plan(branches, target, state()["unions"])
    if not result["can_apply"]:
        raise host_admin.HostError(result["errors"][0], status=400)
    if token != result["token"]:
        raise host_admin.HostError("O plano mudou desde a conferência. Confira de novo.", status=409)
    summary = f"{target} com {', '.join(branches)}"
    host_admin._recorded(
        actor, "unir volumes",
        lambda: host_admin._on_host(MOUNT_SCRIPT, target, *branches, timeout=60).strip() and summary,
    )
    return summary


def unmount(actor: str, target: str) -> None:
    target = _valid_target(target)
    host_admin._recorded(
        actor, "desfazer união",
        lambda: host_admin._on_host(UNMOUNT_SCRIPT, target, timeout=60).strip() and target,
    )


def candidates(volumes: list[dict], unions: list[dict]) -> list[dict]:
    """Lista os volumes do host e diz, para cada um, se pode entrar numa união e por quê. Só leitura."""
    in_union = {src for u in unions for src in u["sources"]}
    rows = []
    for v in volumes:
        reasons = []
        if not any(_under(v["mount"], root) for root in ALLOWED_ROOTS):
            reasons.append("fora de /srv e /mnt (sistema e apps ficam de fora)")
        if v["fs"] not in BRANCH_FS:
            reasons.append(f"sistema de arquivos {v['fs']} não é unido")
        if v.get("read_only"):
            reasons.append("somente leitura")
        if v["mount"] in in_union:
            reasons.append("já faz parte de uma união")
        u = _usage(v)
        rows.append({
            "mount": v["mount"], "fs": v["fs"], "disks": v["disks"],
            "total_gb": u["total_gb"], "used_gb": u["used_gb"], "percent": u["percent"],
            "eligible": not reasons, "reasons": reasons,
        })
    return rows


def candidate_list() -> dict:
    """Entrada da tela: volumes candidatos, uniões existentes e o que ainda falta para executar."""
    unions = state()["unions"]
    rows = candidates(host_disks.host_volumes(), unions)
    return {"volumes": rows, "unions": unions}
