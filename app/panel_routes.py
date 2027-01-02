"""Rotas extras do painel [C18]: configuração persistida fora do Git.

A rota principal é vertice.<domínio>, fixa no infra/docker-compose.yml. Rotas
extras (ex.: home.<domínio>) moram em PANEL_EXTRA_HOSTS no infra/.env — arquivo
não rastreado, que a atualização não move para branch de salvamento nem
sobrescreve — e viram um overlay gerado (docker-compose.panel-routes.yml, também
não rastreado) que o compose do painel e o atualizador sempre incluem. Assim a
rota sobrevive a atualização e recriação do verticelab-ui.
"""
from __future__ import annotations
import re
from pathlib import Path

OVERLAY = "docker-compose.panel-routes.yml"
ENV_KEY = "PANEL_EXTRA_HOSTS"
_SUB_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def parse_extras(text: str, domain: str) -> list[str]:
    """Subdomínios extras a partir do texto salvo (aceita 'home' ou 'home.domínio')."""
    out: list[str] = []
    for item in re.split(r"[,\s]+", (text or "").strip().lower()):
        if not item:
            continue
        sub = item.removesuffix(f".{domain}") if domain else item
        if sub == "vertice" or not _SUB_RE.fullmatch(sub):
            raise ValueError(f"Nome de rota do painel inválido: {item}. Use só letras, números e hífen (ex.: home).")
        if sub not in out:
            out.append(sub)
    return out


def expected_hosts(domain: str, extras: list[str]) -> list[str]:
    if not domain:
        return []
    return [f"vertice.{domain}"] + [f"{sub}.{domain}" for sub in extras]


def overlay_text(domain: str, extras: list[str]) -> str:
    """Overlay que troca a regra do router vertice para principal + extras."""
    hosts = expected_hosts(domain, extras)
    rule = " || ".join(f"Host(`{host}`)" for host in hosts)
    return (
        "# Gerado pelo VerticeLab a partir de PANEL_EXTRA_HOSTS no infra/.env [C18].\n"
        "# Não editar à mão: a próxima geração sobrescreve. Não rastreado pelo Git.\n"
        "services:\n"
        "  verticelab-ui:\n"
        "    labels:\n"
        f'      - "traefik.http.routers.vertice.rule={rule}"\n'
    )


def write_overlay(infra: Path, domain: str, extras: list[str]) -> bool:
    """Grava (ou remove, sem extras) o overlay. Devolve True se o arquivo deve entrar no compose."""
    path = Path(infra) / OVERLAY
    if not domain or not extras:
        path.unlink(missing_ok=True)
        return False
    path.write_text(overlay_text(domain, extras), encoding="utf-8")
    return True


def diagnose(domain: str, extras: list[str], routers: list[dict]) -> list[dict]:
    """Rota esperada x ativa no Traefik, uma linha por host do painel."""
    active: dict[str, dict] = {}
    for router in routers or []:
        for host in re.findall(r"Host\(`([^`]+)`\)", router.get("rule", "")):
            active[host] = router
    out = []
    for index, host in enumerate(expected_hosts(domain, extras)):
        router = active.get(host)
        out.append({
            "host": host,
            "primary": index == 0,
            "active": bool(router) and router.get("status") == "enabled",
            "problem": "" if router and router.get("status") == "enabled"
                       else "O Traefik ainda não tem esta rota ativa. Recrie o painel ou confira o túnel/DNS.",
        })
    return out
