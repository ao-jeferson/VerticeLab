"""Widgets do Início: lista por usuário, criação, ordem, dados externos e edição.

Caminhos /api/widgets/* inalterados. A lógica fica em home_widgets.py e nos módulos de cada tipo.
"""
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import calendar_ics
import feeds
import github_release
import home_widgets
import minecraft
import rates
import trello
import uptime_kuma
import vikunja
import weather
from api.deps import _require_session, _widget_call

router = APIRouter()


class WidgetPlace(BaseModel):
    name: str
    region: str = ""
    lat: float = Field(allow_inf_nan=False)
    lon: float = Field(allow_inf_nan=False)


class WidgetCreate(BaseModel):
    kind: Literal["weather", "notes", "container", "service", "clock", "countdown", "feed", "minecraft", "trello", "uptime-kuma", "calendar", "github", "link", "tasks", "pomodoro", "image", "alerts", "rates", "qrcode", "vikunja"]
    title: str = ""
    target: str = ""
    place: Optional[WidgetPlace] = None


class WidgetNote(BaseModel):
    rev: int
    title: str = ""
    text: str = ""


class WidgetSpan(BaseModel):
    span: Literal[1, 2]


class WidgetTask(BaseModel):
    id: str = Field(max_length=40)
    text: str = Field(max_length=400)
    done: bool = False


class WidgetTasks(BaseModel):
    items: list[WidgetTask] = Field(max_length=home_widgets.MAX_TASKS)


class WidgetHeight(BaseModel):
    height: int = Field(ge=0, le=home_widgets.MAX_HEIGHT)


class WidgetOrder(BaseModel):
    ids: list[str] = Field(max_length=home_widgets.LIMIT)




@router.get("/api/widgets")
def widgets_list(request: Request):
    return {"widgets": home_widgets.read(_require_session(request)["username"]), "max_items": home_widgets.LIMIT}


@router.post("/api/widgets")
def widgets_create(req: WidgetCreate, request: Request):
    user = _require_session(request)["username"]
    return _widget_call(home_widgets.add, user, req.kind, req.title, req.target, req.place and req.place.model_dump())


@router.put("/api/widgets/order")
def widgets_order(req: WidgetOrder, request: Request):
    return {"widgets": _widget_call(home_widgets.reorder, _require_session(request)["username"], req.ids)}


@router.get("/api/widgets/places")
async def widgets_places(request: Request, q: str = Query(default="")):
    _require_session(request)
    if not 2 <= len(q) <= 100:
        raise HTTPException(status_code=422, detail="A busca precisa ter de 2 a 100 letras.")
    try:
        return {"places": await weather.places(q.strip())}
    except weather.WeatherError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/weather")
async def widgets_weather(widget_id: str, request: Request):
    """A cidade vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "weather":
        raise HTTPException(status_code=404, detail="Este widget não mostra o tempo.")
    try:
        return await weather.forecast(item["place"]["lat"], item["place"]["lon"])
    except weather.WeatherError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/feed")
async def widgets_feed(widget_id: str, request: Request):
    """O endereço vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "feed":
        raise HTTPException(status_code=404, detail="Este widget não mostra um feed.")
    try:
        return await feeds.read(item["url"])
    except feeds.FeedError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/minecraft")
async def widgets_minecraft(widget_id: str, request: Request):
    """O endereço vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "minecraft":
        raise HTTPException(status_code=404, detail="Este widget não mostra um servidor Minecraft.")
    return await minecraft.status(item["target"])

@router.get("/api/widgets/{widget_id}/rates")
async def widgets_rates(widget_id: str, request: Request):
    """Cotações da PTAX (dólar, euro e libra). Não depende de nada do widget salvo."""
    _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    try:
        return await rates.latest()
    except rates.RatesError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/calendar")
async def widgets_calendar(widget_id: str, request: Request):
    """O endereço do calendário vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "calendar":
        raise HTTPException(status_code=404, detail="Este widget não mostra um calendário.")
    try:
        return await calendar_ics.read(item["url"])
    except calendar_ics.CalendarError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/uptime-kuma")
async def widgets_uptime_kuma(widget_id: str, request: Request):
    """O endereço da página vem do widget salvo, não da requisição."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "uptime-kuma":
        raise HTTPException(status_code=404, detail="Este widget não mostra uma página de status.")
    try:
        return await uptime_kuma.status(item["url"])
    except uptime_kuma.KumaError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/github")
async def widgets_github(widget_id: str, request: Request):
    """O repositório vem do widget salvo. O token, se houver, fica no servidor."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "github":
        raise HTTPException(status_code=404, detail="Este widget não mostra versões do GitHub.")
    try:
        return await github_release.latest(item["target"])
    except github_release.GithubError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/vikunja")
async def widgets_vikunja(widget_id: str, request: Request):
    """O endereço do projeto vem do widget salvo. O token fica no servidor."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "vikunja":
        raise HTTPException(status_code=404, detail="Este widget não mostra tarefas do Vikunja.")
    try:
        return await vikunja.tasks(item["url"])
    except vikunja.VikunjaError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/api/widgets/{widget_id}/trello")
async def widgets_trello(widget_id: str, request: Request):
    """A lista vem do widget salvo. Chave e token ficam no servidor."""
    item = _widget_call(home_widgets.get, _require_session(request)["username"], widget_id)
    if item["kind"] != "trello":
        raise HTTPException(status_code=404, detail="Este widget não mostra o Trello.")
    try:
        return await trello.cards(item["target"])
    except trello.TrelloError as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.put("/api/widgets/{widget_id}/place")
def widgets_place(widget_id: str, req: WidgetPlace, request: Request):
    return _widget_call(home_widgets.set_place, _require_session(request)["username"], widget_id, req.model_dump())


@router.put("/api/widgets/{widget_id}/tasks")
def widgets_tasks(widget_id: str, req: WidgetTasks, request: Request):
    return _widget_call(home_widgets.set_tasks, _require_session(request)["username"], widget_id, [t.model_dump() for t in req.items])


@router.put("/api/widgets/{widget_id}/span")
def widgets_span(widget_id: str, req: WidgetSpan, request: Request):
    """Largura do widget no Início: 1 (normal) ou 2 (linha inteira)."""
    return _widget_call(home_widgets.set_span, _require_session(request)["username"], widget_id, req.span)


@router.put("/api/widgets/{widget_id}/height")
def widgets_height(widget_id: str, req: WidgetHeight, request: Request):
    """Altura do widget no Início, em px; 0 volta a automática. O conteúdo rola quando passa dela."""
    return _widget_call(home_widgets.set_height, _require_session(request)["username"], widget_id, req.height)


@router.put("/api/widgets/{widget_id}/note")
def widgets_note(widget_id: str, req: WidgetNote, request: Request):
    user = _require_session(request)["username"]
    try:
        return _widget_call(home_widgets.save_note, user, widget_id, req.rev, req.title, req.text)
    except home_widgets.NoteConflict:
        return JSONResponse({"detail": "Esta nota mudou em outro aparelho.", "code": "conflict"}, status_code=409)


@router.delete("/api/widgets/{widget_id}")
def widgets_delete(widget_id: str, request: Request):
    _widget_call(home_widgets.remove, _require_session(request)["username"], widget_id)
    return {"status": "ok"}
