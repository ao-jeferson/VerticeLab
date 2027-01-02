"""Próximos eventos de um calendário .ics (iCalendar), buscado pelo servidor.

Lê eventos únicos. Eventos que se repetem (RRULE) ficam de fora nesta versão.
O servidor guarda a leitura por 15 minutos; o navegador não fala com o site do calendário.
"""
from __future__ import annotations


from __future__ import annotations
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import feeds

FRESH = 15 * 60
USABLE = 6 * 3600
MAX_EVENTS = 5
MAX_CACHED = 50
_cache: dict[str, dict] = {}


class CalendarError(Exception):
    """Site fora do ar ou arquivo que não é um calendário."""


def _unfold(text: str) -> list[str]:
    text = text.replace("\r\n", "\n")
    lines: list[str] = []
    for raw in text.split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        elif raw:
            lines.append(raw)
    return lines


def _prop(line: str) -> tuple[str, dict, str]:
    head, _, value = line.partition(":")
    name, *params = head.split(";")
    options = dict(p.split("=", 1) for p in params if "=" in p)
    return name.upper(), options, value


def _text(value: str) -> str:
    return value.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\").strip()[:200]


def _start(value: str, options: dict) -> tuple[float | None, bool]:
    """Devolve (momento em segundos, dia inteiro?)."""
    try:
        if len(value) == 8:
            return datetime.strptime(value, "%Y%m%d").replace(tzinfo=timezone.utc).timestamp(), True
        if value.endswith("Z"):
            return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).timestamp(), False
        naive = datetime.strptime(value, "%Y%m%dT%H%M%S")
        try:
            zone = ZoneInfo(options["TZID"]) if "TZID" in options else timezone.utc
        except (KeyError, ZoneInfoNotFoundError):
            zone = timezone.utc
        return naive.replace(tzinfo=zone).timestamp(), False
    except ValueError:
        return None, False


def parse(text: str) -> dict:
    title, events, current = "Calendário", [], None
    for line in _unfold(text):
        name, options, value = _prop(line)
        if name == "BEGIN" and value == "VEVENT":
            current = {}
        elif name == "END" and value == "VEVENT":
            if current and current.get("DTSTART") and "RRULE" not in current:
                at, all_day = _start(*current["DTSTART"])
                if at is not None:
                    events.append({"title": current.get("SUMMARY") or "(sem título)", "at": at, "all_day": all_day})
            current = None
        elif current is not None and name in ("DTSTART", "SUMMARY", "RRULE"):
            current[name] = (value, options) if name == "DTSTART" else value
            if name == "SUMMARY":
                current[name] = _text(value)
        elif current is None and name == "X-WR-CALNAME":
            title = _text(value)[:120] or title
    if not events and "BEGIN:VCALENDAR" not in text.upper():
        raise CalendarError("O endereço não tem um calendário .ics.")
    now = time.time() - 86400  # os de hoje, mesmo que já tenham começado
    upcoming = sorted((e for e in events if e["at"] >= now), key=lambda e: e["at"])[:MAX_EVENTS]
    return {"title": title, "events": upcoming}


async def read(url: str) -> dict:
    hit = _cache.get(url)
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    try:
        body, _ = await feeds.fetch(url)
        view = parse(body.decode("utf-8", errors="replace"))
    except (feeds.FeedError, ValueError) as exc:
        if hit and time.time() - hit["at"] < USABLE:
            return hit
        raise CalendarError(str(exc) if isinstance(exc, feeds.FeedError) else "O calendário não pôde ser lido.") from exc
    if len(_cache) >= MAX_CACHED:
        _cache.pop(next(iter(_cache)))
    _cache[url] = {**view, "at": time.time()}
    return _cache[url]
