"""Cliente da API do Komodo (X-API-KEY / X-API-SECRET). Antes morava no main.py.

Paths: POST {url}/read/<Tipo> e POST {url}/execute/<Tipo>, corpo = parâmetros.
"""
from __future__ import annotations
import os
from typing import Optional

import httpx
from fastapi import HTTPException

import admin_sync

KOMODO_API_URL = os.getenv("KOMODO_API_URL", "http://verticelab-komodo-core:9120").rstrip("/")
KOMODO_API_KEY = os.getenv("KOMODO_API_KEY", "")
KOMODO_API_SECRET = os.getenv("KOMODO_API_SECRET", "")
KOMODO_SYNC_NAME = os.getenv("KOMODO_SYNC_NAME", "").strip()


def _komodo_headers() -> Optional[dict]:
    """API key do infra/.env, que o painel cria ou troca sem reiniciar; sem ela, a do ambiente."""
    key, secret = admin_sync.stored_komodo_credentials()
    if not (key and secret):
        key, secret = KOMODO_API_KEY, KOMODO_API_SECRET
    if not (key and secret):
        return None
    return {"X-API-KEY": key, "X-API-SECRET": secret}


def _komodo_configured() -> bool:
    return _komodo_headers() is not None


async def _komodo_call(kind: str, type_name: str, params: Optional[dict] = None):
    if kind not in ("read", "execute"):
        raise ValueError("kind inválido")
    if not _komodo_configured():
        raise HTTPException(status_code=503, detail="Komodo sem credenciais: defina KOMODO_API_KEY e KOMODO_API_SECRET no infra/.env")
    headers = _komodo_headers()
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            r = await client.post(f"{KOMODO_API_URL}/{kind}/{type_name}", headers=headers, json=params or {})
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Komodo inacessível em {KOMODO_API_URL}: {exc}")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Komodo {type_name} falhou: HTTP {r.status_code} {r.text[:200]}")
    try:
        return r.json()
    except Exception:
        return r.text


def _komodo_call_sync(kind: str, type_name: str, params: Optional[dict] = None):
    """Mesma chamada de _komodo_call, para endpoints síncronos (publish usa git via subprocess)."""
    if kind not in ("read", "execute"):
        raise ValueError("kind inválido")
    if not _komodo_configured():
        raise HTTPException(status_code=503, detail="Komodo sem credenciais (KOMODO_API_KEY / KOMODO_API_SECRET)")
    headers = _komodo_headers()
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(f"{KOMODO_API_URL}/{kind}/{type_name}", headers=headers, json=params or {})
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Komodo inacessível em {KOMODO_API_URL}: {exc}")
    if r.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"{type_name}: HTTP {r.status_code} {r.text[:200]}")
    try:
        return r.json()
    except Exception:
        return r.text
