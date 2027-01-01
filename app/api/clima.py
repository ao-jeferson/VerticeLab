"""Clima do Início. Caminho /api/weather inalterado."""
import httpx
from fastapi import APIRouter, Query

from api.deps import _cached_async

router = APIRouter()

# Texto fixo, igual ao Rust: a mensagem da biblioteca difere entre os lados.
ERRO = "Não foi possível ler o clima agora."


def _weather_from(city: str, data) -> dict:
    """Resposta da rota a partir do JSON do wttr.in. Sem rede; o Rust (clima.rs) segue esta."""
    try:
        cur = data["current_condition"][0]
        return {
            "city": city,
            "temp_c": cur["temp_C"],
            "desc": cur["weatherDesc"][0]["value"],
            "humidity": cur["humidity"],
        }
    except Exception:
        return {"city": city, "error": ERRO}


async def _fetch_weather(city: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            r = await client.get(f"https://wttr.in/{city}?format=j1")
            r.raise_for_status()
            data = r.json()
    except Exception:
        return {"city": city, "error": ERRO}
    return _weather_from(city, data)


@router.get("/api/weather")
async def get_weather(city: str = Query("Sao Paulo")):
    # Clima muda devagar: 10 min por cidade.
    return await _cached_async(f"weather:{city}", 600, lambda: _fetch_weather(city))
