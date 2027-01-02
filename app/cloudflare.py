"""Cria na Cloudflare o endereço de um app: a rota no túnel deste servidor e o registro de DNS.

Nada é alterado sem a pessoa confirmar um plano. O plano traz um código: se a situação na Cloudflare
mudar entre a leitura e a confirmação, o código muda e a alteração é recusada.
"""
from __future__ import annotations

import base64
import hashlib
import json

import httpx

API = "https://api.cloudflare.com/client/v4"
SERVICE = "http://verticelab-traefik:80"
CATCH_ALL = {"service": "http_status:404"}
PERMISSIONS = "Conta > Cloudflare Tunnel > Editar, Zona > DNS > Editar e Zona > Zona > Ler"


class CloudflareError(Exception):
    pass


def tunnel_ids(token: str) -> tuple[str, str]:
    """(conta, túnel) que estão dentro do token do túnel."""
    try:
        data = json.loads(base64.b64decode(token + "=" * (-len(token) % 4)))
        return data["a"], data["t"]
    except (ValueError, KeyError, TypeError):
        raise CloudflareError("Este servidor não tem um túnel da Cloudflare configurado.")


def _call(client: httpx.Client, method: str, path: str, **kwargs):
    try:
        r = client.request(method, f"{API}{path}", **kwargs)
        data = r.json()
    except (httpx.HTTPError, ValueError):
        raise CloudflareError("A Cloudflare não respondeu. Tente de novo em instantes.")
    if r.status_code in (401, 403):
        raise CloudflareError(f"A Cloudflare recusou o token da API. Ele precisa destas permissões: {PERMISSIONS}.")
    if r.status_code >= 400 or not isinstance(data, dict) or not data.get("success"):
        errors = data.get("errors") if isinstance(data, dict) else None
        reason = "; ".join(str(e.get("message", "")) for e in errors or [] if isinstance(e, dict))
        raise CloudflareError(f"A Cloudflare recusou o pedido: {reason or f'HTTP {r.status_code}'}")
    return data.get("result")


def connect(api_token: str) -> httpx.Client:
    return httpx.Client(timeout=15.0, headers={"Authorization": f"Bearer {api_token}"})


def _zone(client: httpx.Client, host: str) -> str:
    """Zona que contém o endereço. O domínio do servidor pode ser um subdomínio dela."""
    parts = host.split(".")
    for i in range(1, len(parts) - 1):
        found = _call(client, "GET", "/zones", params={"name": ".".join(parts[i:])})
        if found:
            return found[0]["id"]
    raise CloudflareError(f"O token da API não alcança o domínio de {host}. Inclua a zona dele no token.")


def _config(client: httpx.Client, account: str, tunnel: str) -> dict:
    found = _call(client, "GET", f"/accounts/{account}/cfd_tunnel/{tunnel}/configurations") or {}
    if found.get("source") == "local":
        raise CloudflareError("Este túnel é configurado por um arquivo local, e o painel não pode alterar.")
    return found.get("config") or {}


def _read(client: httpx.Client, tunnel_token: str, host: str) -> dict:
    account, tunnel = tunnel_ids(tunnel_token)
    config = _config(client, account, tunnel)
    zone = _zone(client, host)
    records = _call(client, "GET", f"/zones/{zone}/dns_records", params={"name": host}) or []
    return {
        "account": account, "tunnel": tunnel, "zone": zone, "config": config, "target": f"{tunnel}.cfargotunnel.com",
        "records": [{k: r.get(k) for k in ("id", "type", "content", "proxied")} for r in records
                    if r.get("type") in ("A", "AAAA", "CNAME")],
    }


def _rule(state: dict, host: str) -> dict | None:
    return next((r for r in state["config"].get("ingress") or [] if r.get("hostname") == host and not r.get("path")), None)


def _dns_ok(state: dict) -> bool:
    records = state["records"]
    return len(records) == 1 and records[0]["type"] == "CNAME" and records[0]["content"] == state["target"] and bool(records[0]["proxied"])


def _plan(state: dict, host: str) -> dict:
    steps, replaces = [], []
    rule = _rule(state, host)
    if rule is None:
        steps.append(f"Incluir {host} no túnel deste servidor, com o serviço {SERVICE}.")
    elif rule.get("service") != SERVICE:
        steps.append(f"Trocar o serviço de {host} no túnel deste servidor para {SERVICE}.")
        replaces.append(f"No túnel, {host} hoje leva a {rule.get('service')}.")
    if not _dns_ok(state):
        steps.append(f"{'Trocar' if state['records'] else 'Criar'} o registro de DNS {host}, do tipo CNAME, apontando para o túnel deste servidor.")
        for r in state["records"]:
            where = "outro túnel da Cloudflare" if str(r["content"]).endswith(".cfargotunnel.com") and r["content"] != state["target"] else r["content"]
            replaces.append(f"No DNS, {host} hoje aponta para {where} ({r['type']}).")
    seen = json.dumps([host, state["tunnel"], rule, state["records"]], sort_keys=True)
    return {"host": host, "steps": steps, "replaces": replaces, "code": hashlib.sha256(seen.encode()).hexdigest()[:16]}


def plan(client: httpx.Client, tunnel_token: str, host: str) -> dict:
    """{steps: o que será feito, replaces: o que deixa de valer, code: confirmação}. Só lê."""
    return _plan(_read(client, tunnel_token, host), host)


def with_rule(config: dict, host: str) -> dict:
    """Configuração do túnel com o endereço. O PUT troca tudo: as outras regras e opções vão junto, como estavam."""
    rules = [r for r in config.get("ingress") or [] if r.get("hostname") != host or r.get("path")]
    # A primeira regra que combina vence: a nova fica antes dos curingas e da regra final.
    at = next((i for i, r in enumerate(rules) if not r.get("hostname") or "*" in r["hostname"]), len(rules))
    rules.insert(at, {"hostname": host, "service": SERVICE})
    if rules[-1].get("hostname"):
        rules.append(dict(CATCH_ALL))
    return {**config, "ingress": rules}


def apply(client: httpx.Client, tunnel_token: str, host: str, code: str) -> dict:
    """Executa o plano confirmado. A rota vem antes do DNS: se parar no meio, nada que funcionava deixa de funcionar."""
    state = _read(client, tunnel_token, host)
    current = _plan(state, host)
    if current["code"] != code:
        raise CloudflareError("A configuração na Cloudflare mudou desde a leitura. Confira de novo antes de confirmar.")
    rule = _rule(state, host)
    if rule is None or rule.get("service") != SERVICE:
        _call(client, "PUT", f"/accounts/{state['account']}/cfd_tunnel/{state['tunnel']}/configurations",
              json={"config": with_rule(state["config"], host)})
    if not _dns_ok(state):
        record = {"type": "CNAME", "proxied": True, "name": host, "content": state["target"], "comment": "Criado pelo VerticeLab"}
        zone = f"/zones/{state['zone']}/dns_records"
        if len(state["records"]) > 1:
            raise CloudflareError(f"{host} tem mais de um registro de DNS. Apague os antigos na Cloudflare e tente de novo.")
        if state["records"]:
            _call(client, "PUT", f"{zone}/{state['records'][0]['id']}", json=record)
        else:
            _call(client, "POST", zone, json=record)
    return current


def check(client: httpx.Client, tunnel_token: str, domain: str) -> None:
    """O token da API lê o túnel deste servidor e a zona do domínio? A permissão de gravar só aparece ao gravar."""
    account, tunnel = tunnel_ids(tunnel_token)
    _config(client, account, tunnel)
    zone = _zone(client, f"vertice.{domain}")
    _call(client, "GET", f"/zones/{zone}/dns_records", params={"per_page": 5})
