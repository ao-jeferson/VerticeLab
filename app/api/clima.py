"""Clima do Início. Caminho /api/weather inalterado."""
import httpx
from fastapi import APIRouter, Query

from api.deps import _cached_async

router = APIRouter()


async def _fetch_weather(city: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.get(f"https://wttr.in/{city}?format=j1")
            r.raise_for_status()
            cur = r.json()["current_condition"][0]
            return {
                "city": city,
                "temp_c": cur["temp_C"],
                "desc": cur["weatherDesc"][0]["value"],
                "humidity": cur["humidity"],
            }
    except Exception:
        # Texto fixo, igual ao Rust: a mensagem da biblioteca difere entre os lados.
        return {"city": city, "error": "Não foi possível ler o clima agora."}


@router.get("/api/weather")
async def get_weather(city: str = Query("Sao Paulo")):
    # Clima muda devagar: 10 min por cidade.
    return await _cached_async(f"weather:{city}", 600, lambda: _fetch_weather(city))
