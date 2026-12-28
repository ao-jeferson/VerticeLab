"""Rotas de Arquivos do servidor (só administradores). As regras ficam em host_files.py.

Montado pelo main.py com as checagens de administrador, para não depender do app aqui.
"""

import tempfile
import threading
from typing import Callable, Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import host_admin
import host_files


def router(_require_admin: Callable, _confirm_admin: Callable) -> APIRouter:
    api = APIRouter(prefix="/api/files")

    # --- Arquivos do servidor (só administradores, ver host_files.py) ---

    class FileRoots(BaseModel):
        password: str
        roots: list[str]


    class FileContent(BaseModel):
        path: str
        content: str
        version: Optional[str] = None  # None grava por cima, depois de a pessoa confirmar


    class FileCreate(BaseModel):
        path: str
        kind: Literal["file", "dir"]


    class FileRename(BaseModel):
        path: str
        name: str


    class FileDelete(BaseModel):
        path: str
        confirm: str  # nome do item, para um pedido errado não apagar outra coisa



    def _file_change(actor: dict, action: str, fn, *args):
        """Registra na auditoria o que mudou no servidor e o que falhou."""
        try:
            result = fn(*args)
        except host_files.FilesError as exc:
            host_admin.record(actor["username"], action, f"falhou: {exc}")
            raise
        host_admin.record(actor["username"], action, "aceito")
        return result


    @api.get("/roots")
    def files_roots(request: Request):
        _require_admin(request)
        return {"roots": host_files.roots(), "bases": host_files.BASES, "upload_limit": host_files.UPLOAD_LIMIT}


    @api.put("/roots")
    def files_set_roots(req: FileRoots, request: Request):
        actor = _confirm_admin(request, req.password)
        action = f"liberar pastas em Arquivos: {', '.join(req.roots) or 'nenhuma'}"
        return {"roots": _file_change(actor, action, host_files.set_roots, req.roots)}


    @api.get("")
    def files_list(path: str, request: Request):
        _require_admin(request)
        return host_files.list_dir(path)


    @api.get("/size")
    def files_size(path: str, request: Request):
        _require_admin(request)
        return host_files.tree_size(path)


    @api.get("/duplicates")
    def files_duplicates(path: str, request: Request):
        _require_admin(request)
        return host_files.duplicates(path)


    @api.get("/content")
    def files_read(path: str, request: Request):
        _require_admin(request)
        return host_files.read_text(path)


    @api.put("/content")
    def files_write(req: FileContent, request: Request):
        actor = _require_admin(request)
        return _file_change(actor, f"editar arquivo {req.path}", host_files.write_text, req.path, req.content, req.version)


    @api.post("/create")
    def files_create(req: FileCreate, request: Request):
        actor = _require_admin(request)
        action = f"criar {'pasta' if req.kind == 'dir' else 'arquivo'} {req.path}"
        return {"path": _file_change(actor, action, host_files.create, req.path, req.kind)}


    # O conteúdo vem de fora do painel: o navegador não pode adivinhar o tipo nem rodar nada dele.
    UNTRUSTED_HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
        "Cache-Control": "no-store",
    }


    @api.get("/image")
    def files_image(path: str, request: Request):
        _require_admin(request)
        data, media_type = host_files.image(path)
        return Response(data, media_type=media_type, headers=UNTRUSTED_HEADERS)


    class FileDownload(StreamingResponse):
        """Fecha o conteúdo mesmo se a pessoa cancelar o download: isso remove o container auxiliar."""

        def __init__(self, content, **options):
            super().__init__(content, **options)
            self.content = content

        async def __call__(self, scope, receive, send) -> None:
            try:
                await super().__call__(scope, receive, send)
            finally:
                # Em outra thread, sem esperar: uma requisição cancelada não pode mais usar await.
                threading.Thread(target=self.content.close, daemon=True).start()


    @api.get("/download")
    def files_download(path: str, request: Request):
        actor = _require_admin(request)
        size, content = _file_change(actor, f"baixar arquivo {path}", host_files.download, path)
        name = quote(path.rsplit("/", 1)[-1], safe="")
        headers = {**UNTRUSTED_HEADERS, "Content-Length": str(size), "Content-Disposition": f"attachment; filename*=UTF-8''{name}"}
        return FileDownload(content, media_type="application/octet-stream", headers=headers)


    @api.put("/upload")
    async def files_upload(path: str, request: Request, overwrite: bool = False):
        """O corpo é o próprio arquivo. Fica em disco no container só até ir para o servidor."""
        actor = await run_in_threadpool(_require_admin, request)
        host_files.allowed(path, inside=True)
        size = 0
        with tempfile.TemporaryFile() as spool:
            async for chunk in request.stream():
                size += len(chunk)
                if size > host_files.UPLOAD_LIMIT:
                    raise HTTPException(status_code=413, detail="O painel envia arquivos de até 1 GB.")
                await run_in_threadpool(spool.write, chunk)
            spool.seek(0)
            action = f"{'substituir' if overwrite else 'enviar'} arquivo {path}"
            await run_in_threadpool(_file_change, actor, action, host_files.upload, path, spool, size, overwrite)
        return {"status": "ok"}


    @api.post("/rename")
    def files_rename(req: FileRename, request: Request):
        actor = _require_admin(request)
        return {"path": _file_change(actor, f"renomear {req.path} para {req.name}", host_files.rename, req.path, req.name)}


    @api.post("/delete")
    def files_delete(req: FileDelete, request: Request):
        actor = _require_admin(request)
        if req.confirm != req.path.rsplit("/", 1)[-1]:
            raise HTTPException(status_code=400, detail="Confirme o nome do item que será apagado.")
        _file_change(actor, f"apagar {req.path}", host_files.delete, req.path)
        return {"status": "ok"}


    class FileCopy(BaseModel):
        path: str
        dest_dir: str
        move: bool = False
        confirm: str = ""  # nome do arquivo, exigido só ao mover, como no apagar


    @api.post("/copy")
    def files_copy(req: FileCopy, request: Request):
        actor = _require_admin(request)
        name = req.path.rsplit("/", 1)[-1]
        if req.move and req.confirm != name:
            raise HTTPException(status_code=400, detail="Confirme o nome do arquivo que será movido.")
        verb = "mover" if req.move else "copiar"
        result = _file_change(actor, f"{verb} {req.path} para {req.dest_dir}", host_files.copy, req.path, req.dest_dir, req.move)
        return {"status": "ok", "path": result}


    class FileDeleteMany(BaseModel):
        paths: list[str]
        confirm: str  # quantidade de itens, para um pedido errado não apagar outra coisa


    @api.post("/delete-many")
    def files_delete_many(req: FileDeleteMany, request: Request):
        actor = _require_admin(request)
        if not 1 <= len(req.paths) <= 50:
            raise HTTPException(status_code=400, detail="Escolha de 1 a 50 itens.")
        if req.confirm != str(len(req.paths)):
            raise HTTPException(status_code=400, detail="Confirme a quantidade de itens que será apagada.")
        deleted, failed = 0, []
        for path in req.paths:
            try:
                _file_change(actor, f"apagar {path}", host_files.delete, path)
                deleted += 1
            except host_files.FilesError as exc:
                failed.append({"path": path, "error": str(exc)})
        return {"status": "ok", "deleted": deleted, "failed": failed}

    return api
