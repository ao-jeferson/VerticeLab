"""Cotações do dólar, do euro e da libra pela PTAX, do Banco Central do Brasil.

É um dado público e sem chave. O servidor consulta e guarda por 6 horas, porque a PTAX sai uma vez por dia útil.
"""
from __future__ import annotations


from __future__ import annotations
import time
from datetime import date, timedelta

import httpx

URL = "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/CotacaoMoedaDia(moeda=@moeda,dataCotacao=@dataCotacao)"
CURRENCIES = ("USD", "EUR", "GBP")
FRESH = 6 * 3600
LOOKBACK = 7  # dias para trás, para atravessar fins de semana e feriados
_cache: dict[str, dict] = {}


class RatesError(Exception):
    """A PTAX não respondeu ou não tem cotação recente."""


async def _day(client: httpx.AsyncClient, currency: str, day: date) -> dict | None:
    params = {"@moeda": f"'{currency}'", "@dataCotacao": f"'{day.strftime('%m-%d-%Y')}'", "$format": "json"}
    try:
        r = await client.get(URL, params=params)
        r.raise_for_status()
        rows = r.json().get("value") or []
    except (httpx.HTTPError, ValueError) as exc:
        raise RatesError("O Banco Central não respondeu. Tente de novo daqui a pouco.") from exc
    return rows[-1] if rows else None


async def latest() -> dict:
    hit = _cache.get("latest")
    if hit and time.time() - hit["at"] < FRESH:
        return hit
    found: dict[str, dict] = {}
    day = date.today()
    async with httpx.AsyncClient(timeout=8.0) as client:
        for back in range(LOOKBACK):
            wanted = [c for c in CURRENCIES if c not in found]
            if not wanted:
                break
            current = day - timedelta(days=back)
            for currency in wanted:
                row = await _day(client, currency, current)
                if row:
                    found[currency] = {"moeda": currency, "compra": row["cotacaoCompra"], "venda": row["cotacaoVenda"], "data": row["dataHoraCotacao"][:10]}
    if not found:
        raise RatesError("Sem cotação recente na PTAX.")
    view = {"rates": [found[c] for c in CURRENCIES if c in found]}
    _cache["latest"] = {**view, "at": time.time()}
    return _cache["latest"]
