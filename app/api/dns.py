"""Status do servidor DNS (AdGuard ou Pi-hole). Caminho /api/dns/status inalterado."""
import os

import httpx
from fastapi import APIRouter

from api.deps import _cached_async

router = APIRouter()


async def _fetch_dns_status() -> dict:
    dns_url = os.getenv("DNS_API_URL", "")
    dns_type = os.getenv("DNS_TYPE", "adguard")
    if not dns_url:
        return {"configured": False, "type": dns_type, "status": "Não configurado (defina DNS_API_URL)"}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            endpoint = f"{dns_url}/control/status" if dns_type == "adguard" else f"{dns_url}/admin/api.php?summary"
            r = await client.get(endpoint)
            return {"configured": True, "type": dns_type, "status": "online" if r.status_code < 400 else f"HTTP {r.status_code}"}
    except Exception as exc:
        return {"configured": True, "type": dns_type, "status": f"offline ({exc})"}


@router.get("/api/dns/status")
async def get_dns_status():
    return await _cached_async("dns", 30, _fetch_dns_status)
