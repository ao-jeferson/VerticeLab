"""Arquivos do servidor pelo painel: o que dá para alcançar e o que fica protegido.

O painel não monta pastas do host. Cada operação roda em um container auxiliar sem rede
(host_helper) com files_agent.py, que recusa links simbólicos. As regras daqui valem
sobre o texto do caminho e só funcionam porque nenhum link é seguido.
"""
from __future__ import annotations


from __future__ import annotations
import fnmatch
import io
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import BinaryIO

import docker

import host_helper

ROOTS_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "file-roots.json"
DEFAULT_ROOTS = ["/srv/stacks"]
# Onde um administrador pode liberar pastas. Fora daqui estão o sistema, o Docker e as contas (/etc, /var, /root, /home).
BASES = ("/srv", "/opt", "/mnt", "/media")
MAX_ROOTS = 20
EDIT_LIMIT = 1024 * 1024
PREVIEW_LIMIT = 20 * 1024 * 1024
UPLOAD_LIMIT = 1024 * 1024 * 1024
IMAGE_TYPES = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"GIF87a": "image/gif", b"GIF89a": "image/gif"}

# Dados e segredos da própria plataforma: editar aqui quebra o painel, o Komodo ou os backups.
PROTECTED_DIRS = ["/srv/backups", "/srv/stacks/komodo", "/srv/stacks/kopia", "/opt/containerd"]
PROTECTED_NAMES = (
    ".env", "htpasswd", ".env.*", "*.env", ".git", ".git-credentials", ".ssh", ".gnupg", ".docker", ".netrc",
    "id_rsa*", "id_ed25519*", "id_ecdsa*", "*.pem", "*.key", "*.p12", "*.pfx", "acme.json",
)
ALLOWED_NAMES = (".env.example", ".env.sample", ".env.template")

ERRORS = {
    "not_found": (404, "Não encontrado no servidor."),
    "exists": (409, "Já existe um item com este nome."),
    "changed": (409, "O arquivo mudou no servidor depois que você abriu."),
    "not_dir": (400, "O caminho não é uma pasta."),
    "not_file": (400, "O caminho não é um arquivo comum."),
    "link": (403, "Links simbólicos não são abertos pelo painel, porque podem levar para fora das pastas liberadas."),
    "denied": (403, "O servidor negou o acesso a este item."),
    "read_only": (403, "Este disco está montado somente para leitura."),
    "no_space": (507, "Não há espaço no disco. O arquivo não foi alterado."),
    "bad_name": (400, "Nome longo demais."),
    "too_big": (413, f"O editor abre arquivos de até {EDIT_LIMIT // 1024 // 1024} MB."),
    "incomplete": (400, "O envio foi interrompido. Nada foi gravado."),
    "mounted": (409, "Há um disco ou uma pasta montada neste item. Desmonte no servidor antes."),
    "binary": (415, "Este arquivo não é de texto."),
}


class FilesError(Exception):
    """Falha explicável ao usuário. code identifica a causa para a tela."""

    def __init__(self, code: str, status: int | None = None, message: str | None = None):
        known = ERRORS.get(code, (502, "O servidor não concluiu a operação. Veja os logs do verticelab-ui."))
        super().__init__(message or known[1])
        self.code = code
        self.status = status or known[0]


def clean(path: str) -> PurePosixPath:
    parts = path.split("/")
    if not path.startswith("/") or ".." in parts or len(path) > 4000 or any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise FilesError("bad_path", 400, "Caminho inválido.")
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        raise FilesError("bad_path", 400, "Caminho inválido.")
    return PurePosixPath("/" + "/".join(p for p in parts if p not in ("", ".")))


def _protected_dirs() -> list[PurePosixPath]:
    dirs = [PurePosixPath(d) for d in PROTECTED_DIRS]
    infra = os.getenv("VERTICELAB_HOST_INFRA", "")
    if infra:
        # A pasta da instalação inteira, a menos que ela seja um lugar comum de dados.
        install = PurePosixPath(infra).parent
        shared = {PurePosixPath(p) for p in ("/", *BASES, *DEFAULT_ROOTS)}
        dirs.append(PurePosixPath(infra) if install in shared else install)
    return dirs


def protected_name(name: str) -> bool:
    name = name.lower()
    return name not in ALLOWED_NAMES and any(fnmatch.fnmatchcase(name, pattern) for pattern in PROTECTED_NAMES)


def is_protected(path: PurePosixPath) -> bool:
    return any(path.is_relative_to(d) for d in _protected_dirs()) or any(protected_name(p) for p in path.parts)


def roots() -> list[str]:
    try:
        return json.loads(ROOTS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return list(DEFAULT_ROOTS)


def set_roots(paths: list[str]) -> list[str]:
    chosen = sorted({str(clean(p.strip())) for p in paths})
    if len(chosen) > MAX_ROOTS:
        raise FilesError("bad_root", 400, f"Libere no máximo {MAX_ROOTS} pastas.")
    current = roots()
    for item in chosen:
        path = PurePosixPath(item)
        if len(path.parts) < 3 or f"/{path.parts[1]}" not in BASES:
            raise FilesError("bad_root", 400, f"{item}: escolha uma pasta dentro de {', '.join(BASES)}.")
        if is_protected(path):
            raise FilesError("protected", 403, f"{item}: esta pasta é protegida.")
        if item not in current:
            try:
                _call(path, {"op": "list"})
            except FilesError as exc:
                raise FilesError(exc.code, exc.status, f"{item}: {exc}")
    ROOTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = ROOTS_FILE.with_name(ROOTS_FILE.name + ".tmp")
    tmp.write_text(json.dumps(chosen), encoding="utf-8")
    tmp.replace(ROOTS_FILE)
    return chosen


def reset_roots() -> None:
    ROOTS_FILE.unlink(missing_ok=True)


def allowed(path: str, *, inside: bool = False) -> PurePosixPath:
    """Caminho conferido. Com inside, a própria pasta liberada não serve, só o que está dentro dela."""
    target = clean(path)
    if not any(target.is_relative_to(r) and not (inside and str(target) == r) for r in roots()):
        raise FilesError("outside", 403, "Este caminho está fora das pastas liberadas.")
    if is_protected(target):
        raise FilesError("protected", 403, "Item protegido: guarda segredos ou dados internos da plataforma.")
    return target


def _open(path: PurePosixPath, request: dict, *, write: bool = False, body=None, timeout: float = 30):
    # Monta a pasta de primeiro nível, e não a liberada: o auxiliar confere cada parte
    # do caminho, então um link no meio dele não desvia a montagem.
    return host_helper.exchange(
        ["python", "-I", "/app/files_agent.py"],
        {**request, "parts": list(path.parts[2:])},
        mount=docker.types.Mount("/files", f"/{path.parts[1]}", type="bind", read_only=not write),
        cap_add=("DAC_OVERRIDE", "CHOWN", "FOWNER") if write else ("DAC_READ_SEARCH",),
        body=body,
        timeout=timeout,
    )


@contextmanager
def _session(path: PurePosixPath, request: dict, **options):
    try:
        with _open(path, request, **options) as reply:
            _check(reply.header)
            yield reply
    except TimeoutError:
        raise FilesError("timeout", 504, "O servidor não respondeu a tempo. Um disco de rede pode estar fora do ar.")
    except (docker.errors.DockerException, RuntimeError, OSError) as exc:
        if "bind source path does not exist" in str(exc):
            raise FilesError("not_found")
        print(f"[arquivos] auxiliar falhou: {type(exc).__name__}: {exc}", flush=True)
        raise FilesError("failed")


def _call(path: PurePosixPath, request: dict, **options) -> tuple[dict, bytes]:
    with _session(path, request, **options) as reply:
        return reply.header, b"".join(reply.body)


def _check(header: dict) -> None:
    if "error" in header:
        if header["error"] == "failed":
            print(f"[arquivos] operação falhou: {header.get('detail')}", flush=True)
        raise FilesError(header["error"])


def list_dir(path: str) -> dict:
    target = allowed(path)
    header, _ = _call(target, {"op": "list"})
    entries = [{**e, "protected": is_protected(target / e["name"])} for e in header["entries"]]
    entries.sort(key=lambda e: (e["kind"] != "dir", e["name"].lower()))
    return {"path": str(target), "entries": entries, "truncated": header["truncated"]}


def tree_size(path: str) -> dict:
    target = allowed(path)
    header, _ = _call(target, {"op": "size"}, timeout=180)
    return {"bytes": header["bytes"], "files": header["files"], "partial": header["partial"]}


def duplicates(path: str) -> dict:
    target = allowed(path)
    header, _ = _call(target, {"op": "dupes"}, timeout=600)
    return {k: header[k] for k in ("groups", "total", "wasted", "partial")}


def read_text(path: str) -> dict:
    target = allowed(path, inside=True)
    header, data = _call(target, {"op": "read", "limit": EDIT_LIMIT})
    if len(data) != header["size"]:
        raise FilesError("failed")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise FilesError("binary")
    if "\0" in text:
        raise FilesError("binary")
    return {"path": str(target), "content": text, **header}


def write_text(path: str, content: str, version: str | None) -> dict:
    """version é a que read_text devolveu. None grava por cima do que estiver lá."""
    target = allowed(path, inside=True)
    data = content.encode("utf-8")
    if len(data) > EDIT_LIMIT:
        raise FilesError("too_big")
    header, _ = _call(target, {"op": "write", "size": len(data), "version": version, "limit": EDIT_LIMIT}, write=True, body=io.BytesIO(data))
    return header


def create(path: str, kind: str) -> str:
    target = allowed(path, inside=True)
    _call(target, {"op": "create", "kind": kind}, write=True)
    return str(target)


def image(path: str) -> tuple[bytes, str]:
    """Imagem e tipo, este pelo conteúdo. SVG abre como texto, porque pode conter script."""
    target = allowed(path, inside=True)
    try:
        _, data = _call(target, {"op": "read", "limit": PREVIEW_LIMIT})
    except FilesError as exc:
        if exc.code == "too_big":
            raise FilesError("too_big", 413, f"A prévia abre imagens de até {PREVIEW_LIMIT // 1024 // 1024} MB.")
        raise
    kind = next((t for magic, t in IMAGE_TYPES.items() if data.startswith(magic)), None)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = "image/webp"
    if not kind:
        raise FilesError("not_image", 415, "Este arquivo não é uma imagem JPG, PNG, GIF ou WebP.")
    return data, kind


def download(path: str) -> tuple[int, Iterator[bytes]]:
    """Tamanho e conteúdo. O erro de abertura aparece aqui, antes de a resposta começar."""
    target = allowed(path, inside=True)

    def stream():
        with _session(target, {"op": "download"}, timeout=3600) as reply:
            yield reply.header["size"]
            yield from reply.body

    content = stream()
    return next(content), content


def upload(path: str, data: BinaryIO, size: int, overwrite: bool) -> None:
    target = allowed(path, inside=True)
    request = {"op": "upload", "size": size, "overwrite": overwrite}
    _call(target, request, write=True, body=data, timeout=60 + size / 1_000_000)


def _movable(path: str) -> PurePosixPath:
    target = allowed(path, inside=True)
    keep = [*_protected_dirs(), *(PurePosixPath(r) for r in roots())]
    if any(d.is_relative_to(target) for d in keep):
        raise FilesError("protected", 403, "Esta pasta contém uma pasta liberada ou dados da plataforma.")
    return target


def rename(path: str, name: str) -> str:
    target = _movable(path)
    renamed = allowed(f"{target.parent}/{name}", inside=True)
    if renamed.parent != target.parent:
        raise FilesError("bad_name", message="O nome não pode ter barra.")
    _call(target, {"op": "rename", "name": renamed.name}, write=True)
    return str(renamed)


def delete(path: str) -> None:
    _call(_movable(path), {"op": "delete"}, write=True, timeout=300)


class _Stream:
    """Lê o conteúdo de download() em pedaços, para o upload usar sem guardar o arquivo inteiro."""

    def __init__(self, chunks: Iterator[bytes]):
        self.chunks, self.buf = chunks, b""

    def read(self, size: int = -1) -> bytes:
        while size < 0 or len(self.buf) < size:
            chunk = next(self.chunks, None)
            if chunk is None:
                break
            self.buf += chunk
        out = self.buf if size < 0 else self.buf[:size]
        self.buf = self.buf[len(out):]
        return out


def copy(path: str, dest_dir: str, move: bool = False) -> str:
    """Copia um arquivo para outra pasta liberada. Com move, apaga a origem só depois de a cópia dar certo.
    Pastas ficam de fora: copiar uma árvore inteira ainda não é seguro sem uma prévia."""
    source = _movable(path) if move else allowed(path, inside=True)
    entries = list_dir(str(source.parent))["entries"]
    if not any(e["name"] == source.name and e["kind"] == "file" for e in entries):
        raise FilesError("not_file", 400, "Só dá para copiar ou mover arquivos. Pastas ficam para depois.")
    target_dir = allowed(dest_dir)
    if any(e["name"] == source.name for e in list_dir(str(target_dir))["entries"]):
        raise FilesError("exists", 409, f"Já existe um item chamado {source.name} na pasta de destino.")
    size, chunks = download(str(source))
    upload(f"{target_dir}/{source.name}", _Stream(chunks), size, overwrite=False)
    if move:
        delete(str(source))
    return str(target_dir / source.name)


def details(path: str) -> dict:
    target = allowed(path, inside=True)
    header, _ = _call(target, {"op": "details"})
    return {"path": str(target), "name": target.name, **header}


def file_hash(path: str) -> dict:
    target = allowed(path, inside=True)
    header, _ = _call(target, {"op": "hash"}, timeout=3600)
    return {"path": str(target), **header}


def units() -> dict:
    """Todas as unidades/montagens reais do host, com o que dá para abrir no explorador.

    Uma unidade só abre direto se o ponto de montagem já está numa pasta liberada;
    senão a tela oferece liberar (quando cabe nas bases permitidas). Nada é liberado sozinho.
    """
    import host_disks

    liberadas = roots()
    out = []
    for disk in host_disks.storage().get("disks", []):
        volumes = disk.get("volumes") or [disk]
        for vol in volumes:
            mount = vol.get("mount") or disk.get("mount") or ""
            if not mount:
                continue
            dentro = [r for r in liberadas if r == mount or r.startswith(mount.rstrip("/") + "/")]
            abre = dentro[0] if dentro else (mount if any(mount == r or mount.startswith(r + "/") for r in liberadas) else None)
            pode_liberar = (
                len(PurePosixPath(mount).parts) >= 3
                and f"/{PurePosixPath(mount).parts[1]}" in BASES
                and not is_protected(PurePosixPath(mount))
            )
            out.append({
                "device": disk.get("device", ""), "model": disk.get("model", ""), "type": disk.get("type", ""),
                "mount": mount, "source": vol.get("source", ""), "fs": vol.get("fs", ""),
                "read_only": bool(vol.get("read_only")), "total_gb": vol.get("total_gb"),
                "used_gb": vol.get("used_gb"), "free_gb": vol.get("free_gb"), "percent": vol.get("percent"),
                "open_path": abre, "can_release": bool(pode_liberar and not abre),
            })
    out.sort(key=lambda u: u["mount"])
    return {"units": out, "roots": liberadas}


def docker_mounts() -> dict:
    """Volumes e mounts dos containers, pelo socket do Docker (só admin chama isto).

    O socket é poder de root no host: ele fica montado só no backend do painel,
    nunca é exposto à rede, e esta leitura só lista — não cria nem apaga nada.
    """
    liberadas = roots()

    def browsable(source: str):
        if not source.startswith("/"):
            return None
        for r in liberadas:
            if source == r or source.startswith(r + "/"):
                return source
            if r.startswith(source.rstrip("/") + "/"):
                return r
        return None

    client = docker.from_env(timeout=30)
    mounts, seen = [], set()
    for container in client.api.containers(all=True):
        name = (container.get("Names") or [""])[0].lstrip("/")
        for mount in container.get("Mounts") or []:
            source = mount.get("Source") or ""
            key = (source, mount.get("Destination") or "", name)
            if key in seen:
                continue
            seen.add(key)
            mounts.append({
                "container": name, "state": container.get("State", ""), "type": mount.get("Type", ""),
                "name": mount.get("Name", ""), "source": source, "destination": mount.get("Destination", ""),
                "read_only": not mount.get("RW", True), "open_path": browsable(source),
            })
    volumes = []
    try:
        for vol in client.volumes.list():
            source = vol.attrs.get("Mountpoint", "")
            volumes.append({"name": vol.name, "driver": vol.attrs.get("Driver", ""), "source": source,
                            "open_path": browsable(source)})
    except docker.errors.DockerException:
        volumes = []
    mounts.sort(key=lambda m: (m["container"], m["destination"]))
    return {"mounts": mounts, "volumes": volumes, "socket": "/var/run/docker.sock"}
