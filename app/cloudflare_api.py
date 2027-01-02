"""Rotas para criar endereços na Cloudflare. As regras ficam em cloudflare.py. Só administradores."""
from __future__ import annotations
import re
from typing import Callable

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import cloudflare

KEY = "cloudflare_api_token"
HOST_RE = re.compile(r"(?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")


class Token(BaseModel):
    token: str = Field(max_length=300)


class Host(BaseModel):
    host: str


class Confirm(BaseModel):
    host: str
    code: str = Field(max_length=64)


def router(require_admin: Callable, get_config: Callable[[], dict], set_config: Callable[[dict], None],
           domain: Callable[[], str], log: Callable[[str, str], None]) -> APIRouter:
    api = APIRouter(prefix="/api/cloudflare")

    def tunnel(cfg: dict) -> str:
        token = cfg.get("cloudflare_tunnel_token") or ""
        if not domain() or not token or cfg.get("exposure") == "direct":
            raise HTTPException(status_code=409, detail="Este servidor não usa um túnel da Cloudflare.")
        return token

    def run(host: str, fn):
        # Só endereços do domínio deste servidor.
        if not HOST_RE.fullmatch(host) or not host.endswith(f".{domain()}"):
            raise HTTPException(status_code=400, detail="Este endereço não é do domínio deste servidor.")
        cfg = get_config()
        token = tunnel(cfg)
        if not cfg.get(KEY):
            raise HTTPException(status_code=409, detail="Falta o token da API da Cloudflare.")
        try:
            with cloudflare.connect(cfg[KEY]) as client:
                return fn(client, token)
        except cloudflare.CloudflareError as exc:
            raise HTTPException(status_code=502, detail=str(exc))

    @api.get("")
    def status(request: Request):
        """available: há túnel neste servidor. token: há um token da API guardado (o valor nunca sai daqui)."""
        require_admin(request)
        cfg = get_config()
        uses = bool(domain() and cfg.get("cloudflare_tunnel_token") and cfg.get("exposure") != "direct")
        return {"available": uses, "token": bool(cfg.get(KEY)), "permissions": cloudflare.PERMISSIONS}

    @api.post("/token")
    def save(req: Token, request: Request):
        actor = require_admin(request)
        token = req.token.strip()
        if token:
            if not re.fullmatch(r"[A-Za-z0-9_-]{20,}", token):
                raise HTTPException(status_code=400, detail="Isto não parece um token da API da Cloudflare.")
            try:
                with cloudflare.connect(token) as client:
                    cloudflare.check(client, tunnel(get_config()), domain())
            except cloudflare.CloudflareError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
        set_config({KEY: token})
        log("cloudflare", f"token da API {'salvo' if token else 'apagado'} por {actor['username']}")
        return {"token": bool(token)}

    @api.get("/address")
    def plan(host: str, request: Request):
        require_admin(request)
        return run(host, lambda client, token: cloudflare.plan(client, token, host))

    @api.post("/address")
    def create(req: Confirm, request: Request):
        actor = require_admin(request)
        done = run(req.host, lambda client, token: cloudflare.apply(client, token, req.host, req.code))
        log("cloudflare", f"endereço {req.host} criado no túnel por {actor['username']}")
        return {"status": "ok", "steps": done["steps"]}

    @api.post("/address/auto")
    def create_auto(req: Host, request: Request):
        """Depois de publicar um app: cria sozinho o que só acrescenta. Se algo atual seria trocado, não grava
        e devolve o plano para a pessoa confirmar pela tela (status confirm)."""
        actor = require_admin(request)

        def fn(client, token):
            plan = cloudflare.plan(client, token, req.host)
            if not plan["steps"]:
                return {"status": "ok", "steps": []}
            if plan["replaces"]:
                return {"status": "confirm", "steps": plan["steps"], "replaces": plan["replaces"]}
            cloudflare.apply(client, token, req.host, plan["code"])
            return {"status": "created", "steps": plan["steps"], "replaces": []}

        done = run(req.host, fn)
        if done["status"] == "created":
            log("cloudflare", f"endereço {req.host} criado no túnel por {actor['username']} (automático)")
        return done

    return api
