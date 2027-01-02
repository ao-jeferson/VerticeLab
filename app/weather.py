"""Previsão do tempo pelo Open-Meteo, que não pede cadastro nem chave.

O servidor consulta e guarda por 15 minutos: o navegador nunca fala com o serviço externo.
Uso gratuito só não comercial; os dados são CC BY 4.0 e a tela precisa citar a fonte.
"""

from __future__ import annotations
import time

import httpx

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
PLACES_URL = "https://geocoding-api.open-meteo.com/v1/search"
FRESH = 15 * 60
USABLE = 6 * 3600  # sem internet, a última leitura ainda serve por este tempo
DAYS = 4
MAX_CACHED = 200
_cache: dict[tuple, dict] = {}


class WeatherError(Exception):
    """Serviço fora do ar ou resposta inesperada. A mensagem vai para o usuário."""


async def _get(url: str, params: dict) -> dict:
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(url, params=params)
            r.raise_for_status()
            return r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise WeatherError("O serviço de previsão do tempo não respondeu. Confira a internet do servidor.") from exc


async def places(query: str) -> list[dict]:
    data = await _get(PLACES_URL, {"name": query, "count": 8, "language": "pt", "format": "json"})
    return places_from(data)


def places_from(data: dict) -> list[dict]:
    """Lugares da resposta do geocoding, no formato do widget."""
    return [{
        "name": p["name"],
        "region": ", ".join(x for x in (p.get("admin1"), p.get("country")) if x),
        "lat": p["latitude"], "lon": p["longitude"],
    } for p in data.get("results") or []]


def _view(data: dict) -> dict:
    now, daily = data["current"], data["daily"]
    return {
        "temp": now["temperature_2m"], "feels_like": now["apparent_temperature"],
        "humidity": now["relative_humidity_2m"], "wind_kmh": now["wind_speed_10m"],
        "code": now["weather_code"], "is_day": bool(now["is_day"]),
        "days": [
            {"date": date, "code": code, "max": high, "min": low, "rain": rain}
            for date, code, high, low, rain in zip(
                daily["time"], daily["weather_code"], daily["temperature_2m_max"],
                daily["temperature_2m_min"], daily["precipitation_probability_max"])
        ],
    }


def forecast_from(data: dict) -> dict:
    """Previsão montada; resposta fora do formato vira WeatherError."""
    try:
        return _view(data)
    except (KeyError, TypeError) as exc:
        raise WeatherError("O serviço de previsão do tempo respondeu algo inesperado.") from exc


async def forecast(lat: float, lon: float) -> dict:
    key = (round(lat, 2), round(lon, 2))
    hit = _cache.get(key)
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    try:
        data = await _get(FORECAST_URL, {
            "latitude": key[0], "longitude": key[1], "timezone": "auto", "forecast_days": DAYS,
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,is_day,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        })
        view = forecast_from(data)
    except WeatherError:
        if hit and time.time() - hit["at"] < USABLE:
            return hit
        raise
    if len(_cache) >= MAX_CACHED:
        _cache.pop(next(iter(_cache)))
    _cache[key] = {**view, "at": time.time()}
    return _cache[key]
