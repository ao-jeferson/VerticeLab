"""Lê e grava arquivos do host. Roda só no container auxiliar criado por host_files.py.

Recebe na entrada uma linha JSON e, ao gravar, o conteúdo. Responde do mesmo jeito.
Cada parte do caminho é aberta a partir da pasta anterior com O_NOFOLLOW: um link
simbólico em qualquer ponto é recusado, mesmo que apareça durante a operação.
"""
from __future__ import annotations


from __future__ import annotations
import errno
import hashlib
import json
import os
import shutil
import stat
import sys
import uuid

# Em produção é /files. O teste de paridade local aponta outra pasta por esta variável; o container não a recebe.
MOUNT = os.environ.get("VERTICELAB_AGENTE_MONTAGEM", "/files")
MAX_ENTRIES = 2000
MAX_HASH = 2 * 1024**3  # bytes lidos para comparar arquivos de mesmo tamanho
MAX_GROUPS = 50
MAX_WALK = 200_000  # itens contados antes de parar e avisar que o total é parcial
CHUNK = 256 * 1024

ERRNO_CODES = {
    errno.ENOENT: "not_found",
    errno.EEXIST: "exists",
    errno.ENOTDIR: "not_dir",
    errno.EISDIR: "not_file",
    errno.ELOOP: "link",
    errno.EACCES: "denied",
    errno.EPERM: "denied",
    errno.EROFS: "read_only",
    errno.ENOSPC: "no_space",
    errno.EDQUOT: "no_space",
    errno.ENAMETOOLONG: "bad_name",
    errno.EBUSY: "mounted",
}


class Refused(Exception):
    """Pedido recusado. O texto é o código que host_files.py traduz."""


def kind_of(mode: int) -> str:
    if stat.S_ISDIR(mode):
        return "dir"
    if stat.S_ISREG(mode):
        return "file"
    return "link" if stat.S_ISLNK(mode) else "other"


def open_dir(parts: list) -> int:
    fd = os.open(MOUNT, os.O_RDONLY | os.O_DIRECTORY)
    for part in parts:
        try:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
        except NotADirectoryError:
            linked = stat.S_ISLNK(os.stat(part, dir_fd=fd, follow_symlinks=False).st_mode)
            raise Refused("link" if linked else "not_dir")
        os.close(fd)
        fd = child
    return fd


def open_file(parts: list, flags: int) -> int:
    # O_NONBLOCK: abrir um FIFO não pode travar.
    fd = os.open(parts[-1], flags | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=open_dir(parts[:-1]))
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        raise Refused("not_file")
    return fd


def version(info: os.stat_result) -> str:
    return f"{info.st_mtime_ns}-{info.st_size}"


def write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


def read_all(fd: int, size: int) -> bytes:
    data = b""
    while len(data) < size and (chunk := os.read(fd, size - len(data))):
        data += chunk
    return data


def list_dir(req: dict, body) -> tuple:
    fd = open_dir(req["parts"])
    entries, truncated = [], False
    with os.scandir(fd) as items:
        for item in items:
            if len(entries) == MAX_ENTRIES:
                truncated = True
                break
            try:
                info = item.stat(follow_symlinks=False)
            except OSError:
                continue  # Sumiu durante a leitura.
            # Nome que não é UTF-8 não volta igual do navegador: aparece, mas não abre.
            name = os.fsencode(item.name).decode("utf-8", "replace")
            kind = kind_of(info.st_mode) if name == item.name else "other"
            entries.append({"name": name, "kind": kind, "size": info.st_size, "mtime": int(info.st_mtime)})
    return {"entries": entries, "truncated": truncated}, None


def read(req: dict, body) -> tuple:
    fd = open_file(req["parts"], os.O_RDONLY)
    info = os.fstat(fd)
    if info.st_size > req["limit"]:
        raise Refused("too_big")
    data = read_all(fd, req["limit"])
    return {"size": len(data), "mtime": int(info.st_mtime), "version": version(info)}, [data]


def write(req: dict, body) -> tuple:
    """Grava no próprio arquivo, sem trocá-lo por outro: um app que monta só este arquivo continua vendo as mudanças."""
    data = body.read(req["size"])
    fd = open_file(req["parts"], os.O_RDWR)
    info = os.fstat(fd)
    if req["version"] is not None and req["version"] != version(info):
        raise Refused("changed")
    if info.st_size > req["limit"]:
        raise Refused("too_big")
    old = read_all(fd, info.st_size)
    try:
        os.lseek(fd, 0, os.SEEK_SET)
        write_all(fd, data)
        os.ftruncate(fd, len(data))
        os.fsync(fd)
    except OSError:
        os.lseek(fd, 0, os.SEEK_SET)
        write_all(fd, old)
        os.ftruncate(fd, len(old))
        raise
    return {"version": version(os.fstat(fd))}, None


def create(req: dict, body) -> tuple:
    """Arquivo ou pasta vazia, com o dono da pasta em que fica. Nunca substitui."""
    parent, name = open_dir(req["parts"][:-1]), req["parts"][-1]
    owner = os.fstat(parent)
    if req["kind"] == "dir":
        os.mkdir(name, 0o755, dir_fd=parent)
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    else:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=parent)
    os.fchown(fd, owner.st_uid, owner.st_gid)
    return {}, None


def download(req: dict, body) -> tuple:
    fd = open_file(req["parts"], os.O_RDONLY)
    size = os.fstat(fd).st_size

    def chunks():
        left = size
        while left and (chunk := os.read(fd, min(CHUNK, left))):
            left -= len(chunk)
            yield chunk

    return {"size": size}, chunks()


def upload(req: dict, body) -> tuple:
    """Recebe em um arquivo temporário e só troca o nome no fim: um envio interrompido não deixa metade no lugar."""
    parent, name = open_dir(req["parts"][:-1]), req["parts"][-1]
    owner, mode = os.fstat(parent), 0o644
    try:
        current = os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        pass
    else:
        if not req["overwrite"]:
            raise Refused("exists")
        if not stat.S_ISREG(current.st_mode):
            raise Refused("not_file")
        owner, mode = current, stat.S_IMODE(current.st_mode)
    temp = f".verticelab-{uuid.uuid4().hex}.tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
    try:
        left = req["size"]
        while left:
            chunk = body.read(min(CHUNK, left))
            if not chunk:
                raise Refused("incomplete")
            write_all(fd, chunk)
            left -= len(chunk)
        os.fchown(fd, owner.st_uid, owner.st_gid)
        os.fchmod(fd, mode)
        os.fsync(fd)
        if req["overwrite"]:
            os.rename(temp, name, src_dir_fd=parent, dst_dir_fd=parent)
        else:
            move_new(parent, temp, name)
    except BaseException:
        os.unlink(temp, dir_fd=parent)
        raise
    return {}, None


def move_new(parent: int, source: str, target: str) -> None:
    """Troca o nome sem substituir nada. O rename comum apagaria um arquivo que já tivesse o nome novo."""
    try:
        os.stat(target, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        os.rename(source, target, src_dir_fd=parent, dst_dir_fd=parent)
    else:
        raise Refused("exists")


def rename(req: dict, body) -> tuple:
    move_new(open_dir(req["parts"][:-1]), req["parts"][-1], req["name"])
    return {}, None


def mounted_inside(path: str) -> bool:
    try:
        with open("/proc/self/mountinfo", "rb") as table:
            points = [os.fsdecode(line.split()[4].decode("unicode_escape").encode("latin-1")) for line in table]
        return any(p == path or p.startswith(path + "/") for p in points)
    except FileNotFoundError:
        return False


def delete(req: dict, body) -> tuple:
    parent, name = open_dir(req["parts"][:-1]), req["parts"][-1]
    # Um link é apagado como link: o destino dele não é tocado.
    if not stat.S_ISDIR(os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode):
        os.unlink(name, dir_fd=parent)
        return {}, None
    if mounted_inside("/".join([MOUNT, *req["parts"]])):
        raise Refused("mounted")
    shutil.rmtree(name, dir_fd=parent)
    return {}, None


def tree_size(req: dict, body) -> tuple:
    """Soma o tamanho dos arquivos de uma pasta, sem seguir links. Para ao passar de MAX_WALK itens."""
    total, files, count, partial = 0, 0, 0, False
    stack = [open_dir(req["parts"])]
    try:
        while stack and not partial:
            fd = stack.pop()
            try:
                with os.scandir(fd) as entries:
                    for entry in entries:
                        count += 1
                        if count > MAX_WALK:
                            partial = True
                            break
                        info = entry.stat(follow_symlinks=False)
                        if stat.S_ISDIR(info.st_mode):
                            stack.append(os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd))
                        elif stat.S_ISREG(info.st_mode):
                            total += info.st_size
                            files += 1
            finally:
                os.close(fd)
    finally:
        for fd in stack:
            os.close(fd)
    return {"bytes": total, "files": files, "partial": partial}, None


def walk_files(root_fd: int, prefix: tuple) -> tuple[list, bool]:
    """Arquivos sob uma pasta como (tamanho, partes). Sem seguir links; para ao passar de MAX_WALK itens."""
    found, count, partial = [], 0, False
    stack = [(root_fd, prefix)]
    try:
        while stack and not partial:
            fd, parts = stack.pop()
            try:
                with os.scandir(fd) as entries:
                    for entry in entries:
                        count += 1
                        if count > MAX_WALK:
                            partial = True
                            break
                        info = entry.stat(follow_symlinks=False)
                        if stat.S_ISDIR(info.st_mode):
                            child = os.open(entry.name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                            stack.append((child, (*parts, entry.name)))
                        elif stat.S_ISREG(info.st_mode):
                            found.append((info.st_size, (*parts, entry.name)))
            finally:
                os.close(fd)
    finally:
        for fd, _ in stack:
            os.close(fd)
    return found, partial


def digest(parts: tuple) -> str:
    """SHA-256 de um arquivo, abrindo cada pasta do caminho sem seguir links."""
    fd = open_dir(list(parts[:-1]))
    try:
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    finally:
        os.close(fd)
    try:
        sha = hashlib.sha256()
        while chunk := os.read(file_fd, CHUNK):
            sha.update(chunk)
        return sha.hexdigest()
    finally:
        os.close(file_fd)


def dupes(req: dict, body) -> tuple:
    """Arquivos iguais dentro de uma pasta: só compara o conteúdo dos que têm o mesmo tamanho."""
    root = open_dir(req["parts"])
    base = tuple(req["parts"])
    found, partial = walk_files(root, base)
    by_size: dict[int, list] = {}
    for size, parts in found:
        if size:
            by_size.setdefault(size, []).append(parts)
    groups, hashed = [], 0
    for size in sorted(by_size, reverse=True):
        candidates = by_size[size]
        if len(candidates) < 2:
            continue
        if hashed + size * len(candidates) > MAX_HASH:
            partial = True
            break
        by_hash: dict[str, list] = {}
        for parts in candidates:
            by_hash.setdefault(digest(parts), []).append(parts)
        hashed += size * len(candidates)
        for same in by_hash.values():
            if len(same) > 1:
                groups.append({"size": size, "paths": ["/".join(p[len(base):]) for p in same]})
    groups.sort(key=lambda g: -g["size"] * (len(g["paths"]) - 1))
    wasted = sum(g["size"] * (len(g["paths"]) - 1) for g in groups)
    return {"groups": groups[:MAX_GROUPS], "total": len(groups), "wasted": wasted, "partial": partial}, None


def details(req: dict, body) -> tuple:
    """Metadados de um item sem seguir link. Pasta: contagem imediata; arquivo: tipo pelo conteúdo quando dá."""
    parent, name = open_dir(req["parts"][:-1]), req["parts"][-1]
    info = os.stat(name, dir_fd=parent, follow_symlinks=False)
    out = {"kind": kind_of(info.st_mode), "size": info.st_size, "mtime": int(info.st_mtime),
           "ctime": int(info.st_ctime), "atime": int(info.st_atime), "mode": oct(stat.S_IMODE(info.st_mode)),
           "uid": info.st_uid, "gid": info.st_gid, "links": info.st_nlink, "inode": info.st_ino}
    if stat.S_ISDIR(info.st_mode):
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
        count = 0
        with os.scandir(fd) as items:
            for _ in items:
                count += 1
                if count >= MAX_ENTRIES:
                    break
        out["entries"] = count
        out["entries_partial"] = count >= MAX_ENTRIES
    elif stat.S_ISREG(info.st_mode):
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        head = os.read(fd, 512)
        out["binary"] = b"\0" in head
    return out, None


def hash_file(req: dict, body) -> tuple:
    fd = open_file(req["parts"], os.O_RDONLY)
    sha = hashlib.sha256()
    total = 0
    while chunk := os.read(fd, CHUNK):
        sha.update(chunk); total += len(chunk)
    return {"sha256": sha.hexdigest(), "bytes": total}, None


ACTIONS = {
    "details": details, "hash": hash_file,
    "dupes": dupes,
    "size": tree_size,
    "list": list_dir, "read": read, "write": write, "create": create,
    "download": download, "upload": upload, "rename": rename, "delete": delete,
}


class Body:
    """O conteúdo enviado depois do pedido, com a conta do que falta ler."""

    def __init__(self, source, size: int):
        self.source, self.left = source, size

    def read(self, size: int) -> bytes:
        data = self.source.read(min(size, self.left))
        self.left -= len(data)
        return data

    def discard(self) -> None:
        # Quem envia só lê a resposta depois de mandar tudo: sair antes travaria os dois.
        while self.left and self.read(CHUNK):
            pass


def main() -> None:
    os.umask(0o022)
    source, out = sys.stdin.buffer, sys.stdout.buffer
    req = json.loads(source.readline())
    body, content = Body(source, req.get("size", 0)), None
    try:
        reply, content = ACTIONS[req["op"]](req, body)
    except Refused as exc:
        reply = {"error": str(exc)}
    except OSError as exc:
        reply = {"error": ERRNO_CODES.get(exc.errno, "failed"), "detail": exc.strerror}
    body.discard()
    out.write(json.dumps(reply).encode() + b"\n")
    for chunk in content or ():
        out.write(chunk)
    out.flush()


if __name__ == "__main__":
    main()
