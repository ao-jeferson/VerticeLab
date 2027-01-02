"""Rotas de atualização dos apps. As regras ficam em app_update.py."""

from __future__ import annotations
from typing import Callable, Optional

import docker
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import app_backup
import app_update


class Options(BaseModel):
    auto: Optional[bool] = None
    ignore: Optional[bool] = None


class Run(BaseModel):
    major: bool = False
    accept_data_loss: bool = False


class BatchRun(BaseModel):
    # apps: a lista que a pessoa confirmou na prévia. accept_data_loss: os que ela aceitou perder dados dentro do container.
    apps: list[str]
    accept_data_loss: list[str] = []


def _run(fn, *args):
    try:
        return fn(*args)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc).strip("'"))
    except app_backup.BackupError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except docker.errors.DockerException as exc:
        print(f"[atualização] Docker: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")


def router(require_admin: Callable, refuse_if_busy: Callable[[str], None]) -> APIRouter:
    api = APIRouter(prefix="/api/app-updates")

    @api.get("")
    def overview():
        # Qualquer pessoa com sessão: o Início mostra o aviso. Só diz quais apps têm versão nova.
        return _run(app_update.overview)

    # Antes de /{name}: "batch" não é nome de app.
    @api.get("/batch")
    def batch_overview(request: Request):
        require_admin(request)
        return _run(app_update.batch_preview)

    @api.post("/batch")
    def batch_run(req: BatchRun, request: Request):
        actor = require_admin(request)
        for name in req.apps:
            refuse_if_busy(name)
        try:
            _run(app_update.batch_request, req.apps, req.accept_data_loss, actor["username"])
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return app_backup.status()

    @api.get("/{name}")
    def detail(name: str, request: Request):
        require_admin(request)
        return {**_run(app_update.detail, name), **app_backup.status()}

    @api.put("/{name}")
    def options(name: str, req: Options, request: Request):
        require_admin(request)
        _run(app_update.set_options, name, req.auto, req.ignore)
        return {"status": "ok"}

    @api.post("/{name}/check")
    def check(name: str, request: Request):
        require_admin(request)
        refuse_if_busy(name)
        _run(app_update.check, name)
        return {"status": "ok"}

    @api.post("/{name}/run")
    def run(name: str, req: Run, request: Request):
        actor = require_admin(request)
        refuse_if_busy(name)
        _run(app_update.request, name, req.major, req.accept_data_loss, actor["username"])
        return app_backup.status()

    return api
