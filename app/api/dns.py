"""Status do servidor DNS (AdGuard ou Pi-hole). Caminho /api/dns/status inalterado."""
import httpx
from fastapi import APIRouter

import admin_sync
from api.deps import _cached_async

router = APIRouter()


async def _fetch_dns_status() -> dict:
    # Do infra/.env ou do ambiente, como o resto da configuração; o Rust
    # recebe os mesmos valores pelo compose.
    dns_url = admin_sync.read_setting("DNS_API_URL")
    dns_type = admin_sync.read_setting("DNS_TYPE") or "adguard"
    if not dns_url:
        return {"configured": False, "type": dns_type, "status": "Não configurado (defina DNS_API_URL)"}
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            endpoint = f"{dns_url}/control/status" if dns_type == "adguard" else f"{dns_url}/admin/api.php?summary"
            r = await client.get(endpoint)
            return {"configured": True, "type": dns_type, "status": "online" if r.status_code < 400 else f"HTTP {r.status_code}"}
    except Exception:
        return {"configured": True, "type": dns_type, "status": "offline"}


@router.get("/api/dns/status")
async def get_dns_status():
    return await _cached_async("dns", 30, _fetch_dns_status)
