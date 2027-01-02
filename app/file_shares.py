"""Compartilhamentos de pasta: Samba na rede local e disco WebDAV na URL do domínio.

Regras de segurança:
- Só administrador cria, liga, desliga e revoga (as rotas conferem; aqui ficam as regras).
- A pasta compartilhada tem de estar dentro das pastas liberadas do explorador
  (host_files.allowed), fora das protegidas. Nada fora daí é compartilhado.
- Samba nunca vai para o túnel nem para a internet: é SMB na rede local (portas
  139/445 do host), com usuário e senha próprios, SMB2+ e sem acesso anônimo.
  A senha não vai para o Git: fica no banco de senhas do Samba dentro do volume
  de dados do painel; o arquivo de estado guarda só o hash para o WebDAV.
- WebDAV exige autenticação básica por compartilhamento, é revogável na hora
  (desligar/apagar corta o acesso) e respeita somente-leitura.
"""
from __future__ import annotations


from __future__ import annotations
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
from pathlib import Path

import docker

import host_files

DATA_DIR = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
STATE_FILE = DATA_DIR / "file-shares.json"
SAMBA_DIR = DATA_DIR / "samba"
SAMBA_CONTAINER = "verticelab-samba"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,30}$")
USER_RE = re.compile(r"^[a-z_][a-z0-9_-]{1,31}$")
RESERVED = {"vertice", "www", "api", "admin", "dav", "files", "komodo", "kopia"}


class ShareError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def _load() -> list[dict]:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return []


def _save(shares: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_name(STATE_FILE.name + ".tmp")
    tmp.write_text(json.dumps(shares, indent=1), encoding="utf-8")
    tmp.chmod(0o600)
    tmp.replace(STATE_FILE)


def _hash(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 200_000)
    return f"pbkdf2${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def _check(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt), 200_000)
        return hmac.compare_digest(got, base64.b64decode(digest))
    except (ValueError, TypeError):
        return False


def domain() -> str:
    return (os.getenv("DOMAIN") or "").strip().strip(".")


def public(share: dict) -> dict:
    out = {k: share[k] for k in ("name", "path", "kind", "read_only", "enabled", "username")}
    if share["kind"] == "webdav":
        out["url"] = f"https://{share['name']}.{domain()}/dav/{share['name']}/" if domain() else f"/dav/{share['name']}/"
        out["url_note"] = ("Subdomínio do disco; se ele ainda não responder, use o caminho /dav/ no domínio do painel."
                           if domain() else "Sem domínio configurado: use este caminho no endereço do painel.")
    else:
        out["url"] = f"\\\\<servidor>\\{share['name']}"
        out["url_note"] = "Rede local apenas (SMB). Troque <servidor> pelo IP ou nome do servidor na sua rede."
    return out


def list_shares() -> dict:
    return {"shares": [public(s) for s in _load()], "domain": domain(),
            "samba": _samba_status()}


def create(name: str, path: str, kind: str, read_only: bool, username: str, password: str) -> dict:
    name = name.strip().lower()
    username = username.strip().lower()
    if not NAME_RE.fullmatch(name) or name in RESERVED:
        raise ShareError(400, "Nome do compartilhamento: letras minúsculas, números e hífen, de 2 a 31 caracteres, sem nome reservado.")
    if kind not in ("samba", "webdav"):
        raise ShareError(400, "Tipo deve ser samba ou webdav.")
    if not USER_RE.fullmatch(username):
        raise ShareError(400, "Usuário inválido para o compartilhamento.")
    target = host_files.allowed(path)  # dentro das liberadas, fora das protegidas
    shares = _load()
    if any(s["name"] == name and s["kind"] == kind for s in shares):
        raise ShareError(409, "Já existe um compartilhamento com este nome e tipo.")
    generated = not password
    password = password or secrets.token_urlsafe(18)
    if len(password) < 8:
        raise ShareError(400, "A senha do compartilhamento precisa de pelo menos 8 caracteres.")
    share = {"name": name, "path": str(target), "kind": kind, "read_only": bool(read_only),
             "enabled": True, "username": username, "password_hash": _hash(password)}
    shares.append(share)
    _save(shares)
    warning = ""
    if kind == "samba":
        try:
            _apply_samba(shares, new_user=(username, password))
        except Exception as exc:  # estado fica salvo; a tela mostra o erro e dá para reaplicar ligando de novo
            warning = f"Compartilhamento salvo, mas o Samba não subiu agora: {exc}"
    out = public(share)
    if generated:
        out["generated_password"] = password  # mostrado uma vez, para a pessoa guardar
    if warning:
        out["warning"] = warning
    return out


def set_enabled(name: str, kind: str, enabled: bool) -> dict:
    shares = _load()
    share = next((s for s in shares if s["name"] == name and s["kind"] == kind), None)
    if share is None:
        raise ShareError(404, "Compartilhamento não encontrado.")
    share["enabled"] = bool(enabled)
    _save(shares)
    if kind == "samba":
        _apply_samba(shares)
    return public(share)


def delete(name: str, kind: str) -> dict:
    shares = _load()
    kept = [s for s in shares if not (s["name"] == name and s["kind"] == kind)]
    if len(kept) == len(shares):
        raise ShareError(404, "Compartilhamento não encontrado.")
    _save(kept)
    if kind == "samba":
        _apply_samba(kept)
    return {"status": "ok"}


def authenticate(name: str, username: str, password: str) -> dict | None:
    share = next((s for s in _load()
                  if s["name"] == name and s["kind"] == "webdav" and s["enabled"]), None)
    if share is None or share["username"] != username or not _check(password, share["password_hash"]):
        return None
    # A pasta pode ter saído das liberadas depois de criada: aí o disco fecha.
    try:
        host_files.allowed(share["path"])
    except host_files.FilesError:
        return None
    return share


def smb_conf(shares: list[dict]) -> str:
    lines = [
        "[global]", "   workgroup = WORKGROUP", "   server string = VerticeLab",
        "   security = user", "   map to guest = never", "   server min protocol = SMB2",
        "   smb encrypt = desired", "   load printers = no", "   disable spoolss = yes",
        "   log file = /dev/stdout", "   max log size = 0", "",
    ]
    for share in shares:
        if share["kind"] != "samba" or not share["enabled"]:
            continue
        lines += [
            f"[{share['name']}]", f"   path = /shares/{share['name']}",
            f"   valid users = {share['username']}",
            f"   read only = {'yes' if share['read_only'] else 'no'}",
            "   browseable = yes", "   guest ok = no", "",
        ]
    return "\n".join(lines)


def _samba_status() -> dict:
    try:
        container = docker.from_env(timeout=15).containers.get(SAMBA_CONTAINER)
        return {"container": SAMBA_CONTAINER, "state": container.status}
    except Exception:
        return {"container": SAMBA_CONTAINER, "state": "ausente"}


def _panel_image(client) -> str:
    """Imagem do próprio painel (ela traz o smbd): a do container verticelab-ui."""
    try:
        return client.containers.get("verticelab-ui").image.id
    except Exception:
        return os.getenv("VERTICELAB_IMAGE", "")


def _apply_samba(shares: list[dict], new_user: tuple[str, str] | None = None) -> None:
    """Recria o container do Samba com os compartilhamentos ligados. Sem share ligado, ele sai."""
    client = docker.from_env(timeout=60)
    active = [s for s in shares if s["kind"] == "samba" and s["enabled"]]
    try:
        old = client.containers.get(SAMBA_CONTAINER)
        old.remove(force=True)
    except docker.errors.NotFound:
        pass
    if not active:
        return
    image = _panel_image(client)
    if not image:
        raise ShareError(502, "Não achei a imagem do painel para subir o Samba.")
    SAMBA_DIR.mkdir(parents=True, exist_ok=True)
    (SAMBA_DIR / "smb.conf").write_text(smb_conf(shares), encoding="utf-8")
    volumes = {str(SAMBA_DIR): {"bind": "/etc/samba", "mode": "rw"}}
    for share in active:
        volumes[share["path"]] = {"bind": f"/shares/{share['name']}",
                                  "mode": "ro" if share["read_only"] else "rw"}
    container = client.containers.run(
        image, ["smbd", "--foreground", "--no-process-group", "--configfile=/etc/samba/smb.conf"],
        name=SAMBA_CONTAINER, detach=True, restart_policy={"Name": "unless-stopped"},
        ports={"139/tcp": 139, "445/tcp": 445}, volumes=volumes,
        labels={"verticelab.share": "samba"},
    )
    if new_user:
        username, password = new_user
        container.exec_run(["useradd", "-M", "-s", "/usr/sbin/nologin", username])
        # smbpasswd lê a senha do stdin duas vezes; via API do Docker com socket.
        sock = container.exec_run(["smbpasswd", "-a", "-s", username], stdin=True, socket=True)
        sock._sock.sendall(f"{password}\n{password}\n".encode())
        sock._sock.close()
