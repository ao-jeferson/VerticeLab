"""Restauração do backup da configuração (tar.gz criado por POST /api/backups).

O backup guarda só o arquivo de usuários (auth.json). Restaurar troca esse arquivo, então:
- só um administrador com a senha atual dele confirma;
- o nome do backup precisa ser um arquivo de BACKUP_DIR, sem caminho;
- o membro do tar tem de ser exatamente auth.json, arquivo comum, com a forma esperada;
- o arquivo atual vai para um .antes-da-restauracao antes de ser trocado.
"""

from __future__ import annotations
import json
import re
import shutil
import tarfile
from pathlib import Path

NAME_RE = re.compile(r"^verticelab-[0-9A-Za-z-]+\.tar\.gz$")
MEMBER = "auth.json"
MAX_BYTES = 5 * 1024 * 1024


class RestoreError(ValueError):
    pass


def resolve_backup(backup_dir: Path, name: str) -> Path:
    if not NAME_RE.fullmatch(name or ""):
        raise RestoreError("Nome de backup inválido.")
    target = backup_dir / name
    if not target.is_file():
        raise RestoreError("Backup não encontrado.")
    return target


def read_auth_member(archive: Path) -> bytes:
    with tarfile.open(archive, "r:gz") as tar:
        members = [m for m in tar.getmembers() if m.name == MEMBER]
        if len(members) != 1 or not members[0].isfile():
            raise RestoreError("O backup não tem o arquivo de usuários esperado.")
        if members[0].size > MAX_BYTES:
            raise RestoreError("Arquivo de usuários grande demais.")
        data = tar.extractfile(members[0]).read()
    try:
        parsed = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RestoreError("O arquivo de usuários do backup não é JSON válido.")
    if not isinstance(parsed, dict) or not isinstance(parsed.get("users"), dict):
        raise RestoreError("O arquivo de usuários do backup tem forma inesperada.")
    return data


def restore_auth(backup_dir: Path, name: str, auth_file: Path, lock) -> Path:
    """Troca o arquivo de usuários pelo do backup. Devolve o caminho da cópia de segurança."""
    archive = resolve_backup(backup_dir, name)
    data = read_auth_member(archive)
    with lock:
        safety = auth_file.with_name(auth_file.name + ".antes-da-restauracao")
        if auth_file.exists():
            shutil.copy2(auth_file, safety)
        tmp = auth_file.with_suffix(".restaurando")
        tmp.write_bytes(data)
        tmp.replace(auth_file)
    return safety
