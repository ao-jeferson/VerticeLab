"""Rotas de backup dos apps. As regras ficam em app_backup.py."""

from __future__ import annotations
from typing import Callable, Optional

import docker
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import app_backup
import kopia


class Settings(BaseModel):
    hour: int
    timezone: str
    location: str
    mirror: str = ""


class Password(BaseModel):
    password: str


class Connect(BaseModel):
    key: str


class Schedule(BaseModel):
    frequency: str


class AppOptions(BaseModel):
    frequency: Optional[str] = None
    folders: Optional[dict[str, bool]] = None
    media: Optional[dict[str, bool]] = None  # caminho da pasta -> repositório de mídia próprio
    externo: Optional[bool] = None  # a mídia do app vai ao destino externo (padrão: vai)


class Restore(BaseModel):
    password: str
    snapshot: str
    with_version: bool = False


def _run(fn, *args):
    try:
        return fn(*args)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except app_backup.BackupError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except kopia.KopiaError as exc:
        raise HTTPException(status_code=502, detail=f"O Kopia não conseguiu: {exc}.")
    except docker.errors.DockerException as exc:
        print(f"[backup] Docker: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")


def router(require_admin: Callable, confirm_admin: Callable, apply_version: Callable[[str, dict, str], str]) -> APIRouter:
    """apply_version(app, backup, quem) põe no ar a versão do app da data do backup e devolve um aviso ou vazio."""
    api = APIRouter(prefix="/api/app-backups")

    @api.get("")
    def overview():
        # Qualquer pessoa com sessão: o Início mostra o resumo. Não leva a chave nem as pastas.
        return _run(app_backup.overview)

    @api.get("/status")
    def status(request: Request):
        require_admin(request)
        return app_backup.status()

    @api.get("/mirror-preview")
    def mirror_preview(request: Request):
        # Mede o disco do destino externo: só administrador.
        require_admin(request)
        return _run(app_backup.mirror_preview)

    @api.put("/settings")
    def settings(req: Settings, request: Request):
        require_admin(request)
        _run(app_backup.update_settings, req.hour, req.timezone, req.location, req.mirror)
        return _run(app_backup.overview)

    @api.post("/recovery-key")
    def recovery_key(req: Password, request: Request):
        confirm_admin(request, req.password)
        return {"key": app_backup.recovery_key()}

    @api.post("/connect")
    def connect(req: Connect, request: Request):
        require_admin(request)
        _run(app_backup.connect_existing, req.key.strip())
        return _run(app_backup.overview)

    @api.post("/schedule")
    def schedule(req: Schedule, request: Request):
        require_admin(request)
        _run(app_backup.schedule_all, req.frequency)
        return _run(app_backup.overview)

    @api.get("/apps/{name}")
    def detail(name: str, request: Request):
        require_admin(request)
        return {**_run(app_backup.detail, name), **app_backup.status()}

    @api.get("/apps/{name}/sizes")
    def sizes(name: str, request: Request):
        require_admin(request)
        return _run(app_backup.sizes, name)

    @api.put("/apps/{name}")
    def update(name: str, req: AppOptions, request: Request):
        require_admin(request)
        _run(app_backup.update_app, name, req.frequency, req.folders, req.media, req.externo)
        return {"status": "ok"}

    @api.post("/apps/{name}/run")
    def run(name: str, request: Request):
        require_admin(request)
        _run(app_backup.request_backup, name)
        return app_backup.status()

    @api.post("/apps/{name}/restore")
    def restore(name: str, req: Restore, request: Request):
        actor = confirm_admin(request, req.password)
        after = None
        if req.with_version:
            def after(chosen: dict) -> str:
                return apply_version(chosen["tags"]["app"], chosen, actor["username"])
        _run(app_backup.request_restore, name, req.snapshot, after)
        return app_backup.status()

    return api
