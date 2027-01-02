"""Rotas do Komodo e dos deploys. Caminhos /api/* inalterados.

O cliente da API fica em app/komodo_cliente.py; o registro de deploys fica no main
(DEPLOYS), porque publicação e apps também o usam.
"""
import re

from fastapi import APIRouter, HTTPException

import komodo_setup
from api.deps import _cached_async, _invalidate, _log_activity
from komodo_cliente import _komodo_call, _komodo_configured, KOMODO_API_URL

router = APIRouter()

CONTAINER_NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,126}$")

# Deploy interrompido pela limpeza de imagens do Komodo -> id da segunda e última tentativa.
DEPLOY_RETRIES: dict[str, str] = {}


@router.get("/api/deploys/{update_id}")
async def deploy_status(update_id: str):
    """Andamento de um deploy pedido ao Komodo: running, ok ou failed, com o motivo da falha."""
    if not re.fullmatch(r"[0-9a-f]{24}", update_id):
        raise HTTPException(status_code=400, detail="Deploy inválido.")
    update = await _komodo_call("read", "GetUpdate", {"id": DEPLOY_RETRIES.get(update_id, update_id)})
    if update.get("status") != "Complete":
        return {"state": "running", "error": ""}
    if update_id not in DEPLOY_RETRIES and komodo_setup.interrupted_by_prune(update):
        # Marca antes de pedir: outra aba consultando o mesmo deploy não pede de novo.
        DEPLOY_RETRIES[update_id] = update_id
        again = await _komodo_call("execute", "DeployStack", {"stack": update["target"]["id"]})
        new_id = (again.get("_id") or {}).get("$oid")
        if new_id:
            DEPLOY_RETRIES[update_id] = new_id
            return {"state": "running", "error": ""}
    _invalidate("containers")
    if update.get("success"):
        return {"state": "ok", "error": ""}
    return {"state": "failed", "error": komodo_setup.failure_reason(update)}


@router.get("/api/komodo/status")
async def get_komodo_status():
    if not _komodo_configured():
        raise HTTPException(status_code=503, detail="Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env")
    version = await _komodo_call("read", "GetVersion")
    return {"installed": True, "url": KOMODO_API_URL, "status": "online", "version": version}


async def _fetch_komodo_stacks() -> dict:
    version = await _komodo_call("read", "GetVersion")
    raw = await _komodo_call("read", "ListStacks", {})
    items = raw if isinstance(raw, list) else (raw.get("stacks", []) if isinstance(raw, dict) else [])
    stacks = []
    for item in items:
        if not isinstance(item, dict):
            continue
        info = item.get("info") or {}
        stacks.append({
            "name": item.get("name") or item.get("id") or "?",
            "server": info.get("server_id") or item.get("server") or "",
            "state": info.get("state") or item.get("state") or "",
        })
    return {"version": version, "stacks": stacks}


@router.get("/api/komodo/stacks")
async def get_komodo_stacks():
    # Lista de stacks do Komodo: 30 s. Erros não entram no cache.
    # Leitura degrada com estado honesto: sem credenciais ou com o Komodo
    # inacessível, responde available=False em vez de 503, para a tela Casa
    # não quebrar nem poluir o console. Deploy e status seguem estritos.
    if not _komodo_configured():
        return {"available": False, "stacks": [],
                "message": "Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env"}
    try:
        data = await _cached_async("komodo_stacks", 30, _fetch_komodo_stacks)
    except HTTPException as exc:
        if exc.status_code in (502, 503):
            return {"available": False, "stacks": [], "message": str(exc.detail)}
        raise
    return {"available": True, **data}


@router.post("/api/komodo/stacks/{name}/deploy")
async def deploy_komodo_stack(name: str):
    if not CONTAINER_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nome de app inválido")
    result = await _komodo_call("execute", "DeployStack", {"stack": name})
    _invalidate("komodo_stacks")
    _log_activity("komodo", f"Deploy de {name} enviado ao Komodo")
    return {"status": "ok", "message": f"Deploy de {name} enviado ao Komodo.", "update": result}
