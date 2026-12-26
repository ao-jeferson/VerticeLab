"""Rotas de Configurações > Lojas: listar, ativar, desativar, excluir, adicionar e ver os apps instalados de cada loja."""
import re
from typing import Callable

import docker
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import stores


class StoreAdd(BaseModel):
    url: str = Field(max_length=300)


class StoreToggle(BaseModel):
    enabled: bool


def router(require_admin: Callable, after_change: Callable[[], None], log: Callable[[str, str], None]) -> APIRouter:
    api = APIRouter(prefix="/api/stores")

    def found(store_id: str) -> dict:
        try:
            return stores.get(store_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Esta loja não está na lista.")

    @api.get("")
    def list_stores(request: Request):
        require_admin(request)
        out = []
        for store in stores.read():
            data = stores.cached(store["id"])
            out.append({**store, "stats": {"total": len(data["apps"]), "skipped": len(data["skipped"]), "commit": data["commit"][:12], "checked_at": data["checked_at"]}})
        return {"stores": out}

    @api.post("")
    def add(req: StoreAdd, request: Request):
        actor = require_admin(request)
        try:
            store = stores.add(req.url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        log("lojas", f"loja {store['name']} adicionada por {actor['username']}")
        return store

    @api.patch("/{store_id}")
    def toggle(store_id: str, req: StoreToggle, request: Request):
        require_admin(request)
        found(store_id)
        after_change()
        return stores.set_enabled(store_id, req.enabled)

    @api.delete("/{store_id}")
    def remove(store_id: str, request: Request):
        actor = require_admin(request)
        found(store_id)
        try:
            store = stores.remove(store_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        after_change()
        log("lojas", f"loja {store['name']} excluída por {actor['username']}")
        return {"removed": store_id, "message": f"Loja {store['name']} excluída. Os apps já instalados por ela continuam no servidor."}

    @api.post("/restore")
    def restore(request: Request):
        require_admin(request)
        back = stores.restore()
        after_change()
        return {"restored": back}

    @api.post("/{store_id}/refresh")
    def refresh(store_id: str, request: Request):
        require_admin(request)
        store = found(store_id)
        try:
            data = stores.refresh(store)
        except ValueError as exc:
            raise HTTPException(status_code=502, detail=str(exc))
        after_change()
        return {"total": len(data["apps"]), "skipped": len(data["skipped"]), "checked_at": data["checked_at"]}

    @api.get("/{store_id}/installed")
    def installed(store_id: str, request: Request):
        """Apps desta loja que estão no servidor, com o estado de cada container e o endereço."""
        require_admin(request)
        found(store_id)
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,60}", store_id):
            raise HTTPException(status_code=400, detail="Loja inválida.")
        try:
            client = docker.from_env()
            containers = client.containers.list(all=True, filters={"label": f"{stores.LABEL}={store_id}"})
        except docker.errors.DockerException as exc:
            raise HTTPException(status_code=502, detail=f"Docker indisponível: {exc}")
        apps: dict[str, dict] = {}
        for c in containers:
            name = c.labels.get("com.docker.compose.project") or c.name
            entry = apps.setdefault(name, {"app": name, "status": "parado", "containers": [], "networks": set()})
            entry["containers"].append({"name": c.name, "status": c.status, "image": c.attrs["Config"]["Image"]})
            entry["networks"].update(c.attrs.get("NetworkSettings", {}).get("Networks", {}).keys())
            if c.status == "running":
                entry["status"] = "rodando"
        for entry in apps.values():
            entry["networks"] = sorted(entry["networks"])
        return {"apps": sorted(apps.values(), key=lambda a: a["app"])}

    return api
