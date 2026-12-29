"""Rotas do Início: lista de tarefas e atalhos externos. Caminhos /api/* inalterados."""
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

import shortcuts
from api.deps import _log_activity, _require_admin

router = APIRouter()

TODOS_FILE = Path("/tmp/verticelab-todos.json")


class TodoItem(BaseModel):
    text: str
    done: bool = False


@router.get("/api/todos")
def get_todos():
    if not TODOS_FILE.exists():
        default = [
            {"text": "Configurar Webhook GitHub → Komodo", "done": False},
            {"text": "Proteger rotas no Cloudflare Access", "done": False},
            {"text": "Agendar backup no Kopia", "done": False},
        ]
        TODOS_FILE.write_text(json.dumps(default), encoding="utf-8")
    return {"todos": json.loads(TODOS_FILE.read_text(encoding="utf-8"))}


@router.post("/api/todos")
def save_todos(items: list[TodoItem]):
    TODOS_FILE.write_text(json.dumps([i.model_dump() for i in items], indent=2), encoding="utf-8")
    return {"status": "ok"}


# ---------- Atalhos externos do Início ----------
class ShortcutCreate(BaseModel):
    name: str
    url: str


@router.get("/api/shortcuts")
def list_shortcuts():
    return {"shortcuts": shortcuts.read()}


@router.post("/api/shortcuts")
def create_shortcut(req: ShortcutCreate, request: Request):
    actor = _require_admin(request)
    try:
        item = shortcuts.add(req.name, req.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    _log_activity("atalho", f"{item['name']} criado por {actor['username']}")
    return item


@router.delete("/api/shortcuts/{item_id}")
def delete_shortcut(item_id: str, request: Request):
    actor = _require_admin(request)
    try:
        name = shortcuts.remove(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Este atalho já foi removido.")
    _log_activity("atalho", f"{name} removido por {actor['username']}")
    return {"message": f"Atalho {name} removido."}


