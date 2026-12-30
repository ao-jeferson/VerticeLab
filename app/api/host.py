"""Administração do host: nome, fuso, atualizações, serviços, discos, Docker, energia etc.

Caminhos /api/host/* inalterados. Regras de ação em host_admin.py e nos módulos host_*.
"""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import disk_usage
import docker
import host_admin
import host_certs
import host_checks as host_checks_mod
import host_logs as host_logs_mod
import host_orphans
import host_storage as host_storage_mod
import host_union
import panel_update
import release_notes
from api.deps import _confirm_admin, _require_admin, _require_session

router = APIRouter()


# --- Administração do host (ações fixas, ver host_admin.py) ---

class HostnameUpdate(BaseModel):
    hostname: str


class TimezoneUpdate(BaseModel):
    timezone: str


class HostConfirm(BaseModel):
    password: str


class AutoUpdates(HostConfirm):
    enabled: bool


class ServiceRestart(HostConfirm):
    service: str


class DockerCleanup(HostConfirm):
    unused_images: bool = False


class PowerRequest(HostConfirm):
    action: str


def _host_action(message: str, fn, *args) -> dict:
    try:
        fn(*args)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": message}


@router.get("/api/host/admin")
def host_admin_state(request: Request):
    _require_admin(request)
    try:
        return {**host_admin.state(), "audit": host_admin.audit()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.put("/api/host/hostname")
def host_set_hostname(req: HostnameUpdate, request: Request):
    actor = _require_admin(request)
    name = req.hostname.strip().lower()
    return _host_action(f"Nome do servidor alterado para {name}.", host_admin.set_hostname, actor["username"], name)


@router.put("/api/host/timezone")
def host_set_timezone(req: TimezoneUpdate, request: Request):
    actor = _require_admin(request)
    zone = req.timezone.strip()
    return _host_action(f"Fuso horário alterado para {zone}.", host_admin.set_timezone, actor["username"], zone)


@router.post("/api/host/updates/check")
def host_check_updates(request: Request):
    actor = _require_admin(request)
    return _host_action("Lista de atualizações renovada.", host_admin.check_updates, actor["username"])


@router.post("/api/host/updates/install")
def host_install_updates(req: HostConfirm, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action("Atualização iniciada.", host_admin.install_updates, actor["username"])


@router.put("/api/host/updates/automatic")
def host_auto_updates(req: AutoUpdates, request: Request):
    actor = _confirm_admin(request, req.password)
    message = "Ligando as atualizações automáticas." if req.enabled else "Atualizações automáticas desligadas."
    return _host_action(message, host_admin.set_auto_updates, actor["username"], req.enabled)


@router.get("/api/host/certificados-portas")
def host_certs_ports(request: Request):
    _require_admin(request)
    return host_certs.estado()


@router.get("/api/host/arquivos-orfaos")
def host_orphan_files(request: Request):
    _require_admin(request)
    try:
        return host_orphans.orfaos()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"não consegui listar as pastas: {exc}")


@router.get("/api/host/logs-tamanho")
def host_logs_size(request: Request):
    _require_admin(request)
    try:
        return host_logs_mod.tamanhos()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"não consegui medir os logs: {exc}")


@router.get("/api/host/conferencias")
def host_checks(request: Request):
    _require_admin(request)
    try:
        return host_checks_mod.conferencias()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"não consegui conferir: {exc}")


@router.get("/api/host/services")
def host_services(request: Request):
    _require_admin(request)
    try:
        return {"services": host_admin.services()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/host/services/restart")
def host_restart_service(req: ServiceRestart, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"{req.service} reiniciado.", host_admin.restart_service, actor["username"], req.service)


@router.get("/api/host/logs")
def host_logs(request: Request, service: str = "", errors: bool = False):
    _require_admin(request)
    try:
        return {"lines": host_admin.logs(service, errors)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/host/disk-usage")
def host_disk_usage(request: Request):
    _require_admin(request)
    return disk_usage.view()


@router.post("/api/host/disk-usage")
def host_disk_usage_start(request: Request):
    _require_admin(request)
    try:
        disk_usage.start()
    except docker.errors.DockerException as exc:
        print(f"[espaço] Docker indisponível: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")
    return disk_usage.view()


@router.get("/api/host/disk-usage/files")
def host_disk_usage_files(request: Request, path: str):
    _require_admin(request)
    try:
        return {"path": path, "files": disk_usage.top_files(path)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except TimeoutError:
        raise HTTPException(status_code=504, detail="A pasta é grande demais para listar agora. Tente de novo depois.")
    except docker.errors.DockerException as exc:
        print(f"[espaço] Docker indisponível: {exc}", flush=True)
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")


@router.get("/api/host/docker")
def host_docker_usage(request: Request):
    _require_admin(request)
    try:
        return host_admin.docker_usage()
    except host_admin.HostError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.post("/api/host/docker/clean")
def host_docker_clean(req: DockerCleanup, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        summary = host_admin.clean_docker(actor["username"], req.unused_images)
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": f"Limpeza concluída: {summary}."}


class CleanupRun(HostConfirm):
    item: str


@router.get("/api/host/cleanup")
def host_cleanup_preview(request: Request):
    _require_admin(request)
    return {"items": host_admin.cleanup_preview()}


@router.post("/api/host/cleanup/run")
def host_cleanup_run(req: CleanupRun, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        summary = host_admin.clean(actor["username"], req.item)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": f"Limpeza concluída: {summary}."}
class TuningApply(HostConfirm):
    id: str


@router.get("/api/host/tuning")
def host_tuning(request: Request):
    _require_admin(request)
    try:
        return {"items": host_admin.tuning()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@router.post("/api/host/tuning/apply")
def host_tuning_apply(req: TuningApply, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action("Ajuste aplicado. Confira o registro do servidor.", host_admin.apply_tuning, actor["username"], req.id)


class OrphanDelete(HostConfirm):
    name: str


@router.post("/api/host/orphans/delete")
def host_orphan_delete(req: OrphanDelete, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"Pasta {req.name} apagada.", host_admin.delete_orphan, actor["username"], req.name)


import host_storage


class UnifyMove(HostConfirm):
    path: str


@router.get("/api/host/storage")
def host_storage_view(request: Request):
    _require_admin(request)
    try:
        return {"folders": host_storage_mod.metadata(), "unify": host_storage_mod.unify_plan()}
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    except docker.errors.DockerException:
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Docker.")


@router.post("/api/host/unify/apply")
def host_unify_apply(req: UnifyMove, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"Pasta {req.path} movida para /srv/stacks.", host_storage_mod.unify_apply, actor["username"], req.path)


# --- Atualização do próprio VerticeLab pelas releases (ver panel_update.py) ---

class PanelInstall(HostConfirm):
    tag: str


# --- União de volumes com mergerfs (ver host_union.py). Só administrador; montar e desmontar pedem a senha ---

class UnionPlan(BaseModel):
    branches: list[str]
    target: str


class UnionMount(UnionPlan, HostConfirm):
    token: str


class UnionUnmount(HostConfirm):
    target: str


@router.get("/api/host/union/candidates")
def host_union_candidates(request: Request):
    _require_admin(request)
    try:
        return host_union.candidate_list()
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@router.get("/api/host/union")
def host_union_state(request: Request):
    _require_admin(request)
    try:
        return host_union.state()
    except host_admin.HostError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@router.post("/api/host/union/plan")
def host_union_plan(req: UnionPlan, request: Request):
    _require_admin(request)
    try:
        return host_union.plan(req.branches, req.target, host_union.state()["unions"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/host/union/mount")
def host_union_mount(req: UnionMount, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(
        f"União criada em {req.target}.", lambda: host_union.mount(actor["username"], req.branches, req.target, req.token)
    )


@router.post("/api/host/union/unmount")
def host_union_unmount(req: UnionUnmount, request: Request):
    actor = _confirm_admin(request, req.password)
    return _host_action(f"União desfeita em {req.target}.", host_union.unmount, actor["username"], req.target)


@router.get("/api/host/panel-update")
def panel_update_state(request: Request):
    _require_admin(request)
    return panel_update.view()


@router.post("/api/host/panel-update/check")
def panel_update_check(request: Request):
    _require_admin(request)
    try:
        return panel_update.verificar()
    except panel_update.UpdateError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))


@router.post("/api/host/panel-update/install")
def panel_update_install(req: PanelInstall, request: Request):
    actor = _confirm_admin(request, req.password)
    try:
        panel_update.instalar(req.tag, actor["username"])
    except panel_update.UpdateError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc))
    return {"status": "ok", "message": "Atualização do VerticeLab iniciada. O painel pode ficar fora do ar por alguns minutos."}


@router.get("/api/host/release-notes")
def release_notes_view(request: Request):
    _require_session(request)
    return release_notes.view()


@router.post("/api/host/power")
def host_power(req: PowerRequest, request: Request):
    actor = _confirm_admin(request, req.password)
    done = "O servidor vai reiniciar em alguns segundos." if req.action == "restart" else "O servidor vai desligar em alguns segundos."
    return _host_action(done, host_admin.power, actor["username"], req.action)


# Arquivos do servidor: rotas em files_api.py; o erro de arquivo vale para o app inteiro.
