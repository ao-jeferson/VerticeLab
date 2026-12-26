"""Arquivos do servidor pelo painel: o que dá para alcançar e o que fica protegido.

O painel não monta pastas do host. Cada operação roda em um container auxiliar sem rede
(host_helper) com files_agent.py, que recusa links simbólicos. As regras daqui valem
sobre o texto do caminho e só funcionam porque nenhum link é seguido.
"""

import fnmatch
import io
import json
import os
from pathlib import Path, PurePosixPath

import docker

import host_helper

ROOTS_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "file-roots.json"
DEFAULT_ROOTS = ["/srv/stacks"]
# Onde um administrador pode liberar pastas. Fora daqui estão o sistema, o Docker e as contas (/etc, /var, /root, /home).
BASES = ("/srv", "/opt", "/mnt", "/media")
MAX_ROOTS = 20
EDIT_LIMIT = 1024 * 1024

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


def _call(path: PurePosixPath, request: dict, **options) -> tuple[dict, bytes]:
    try:
        with _open(path, request, **options) as reply:
            _check(reply.header)
            return reply.header, b"".join(reply.body)
    except TimeoutError:
        raise FilesError("timeout", 504, "O servidor não respondeu a tempo. Um disco de rede pode estar fora do ar.")
    except (docker.errors.DockerException, RuntimeError, OSError) as exc:
        if "bind source path does not exist" in str(exc):
            raise FilesError("not_found")
        print(f"[arquivos] auxiliar falhou: {type(exc).__name__}: {exc}", flush=True)
        raise FilesError("failed")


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
