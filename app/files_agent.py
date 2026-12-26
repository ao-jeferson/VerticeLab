"""Lê e grava arquivos do host. Roda só no container auxiliar criado por host_files.py.

Recebe na entrada uma linha JSON e, ao gravar, o conteúdo. Responde do mesmo jeito.
Cada parte do caminho é aberta a partir da pasta anterior com O_NOFOLLOW: um link
simbólico em qualquer ponto é recusado, mesmo que apareça durante a operação.
"""

import errno
import json
import os
import stat
import sys

MOUNT = "/files"
MAX_ENTRIES = 2000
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


ACTIONS = {"list": list_dir, "read": read, "write": write, "create": create}


def main() -> None:
    os.umask(0o022)
    source, out = sys.stdin.buffer, sys.stdout.buffer
    req = json.loads(source.readline())
    content = None
    try:
        reply, content = ACTIONS[req["op"]](req, source)
    except Refused as exc:
        reply = {"error": str(exc)}
    except OSError as exc:
        reply = {"error": ERRNO_CODES.get(exc.errno, "failed"), "detail": exc.strerror}
    out.write(json.dumps(reply).encode() + b"\n")
    for chunk in content or ():
        out.write(chunk)
    out.flush()


if __name__ == "__main__":
    main()
