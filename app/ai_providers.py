"""Adaptadores dos provedores de IA: API compatível com OpenAI e API nativa da Anthropic. [IA]

Só a lista de modelos é consultada (GET). Ela não gasta tokens e serve de teste de conexão.
O resultado é um estado, nunca uma exceção, e nenhuma mensagem traz a chave.
"""

from __future__ import annotations
from urllib.parse import urlsplit

import httpx

KINDS = ("openai", "anthropic")
ANTHROPIC_BASE = "https://api.anthropic.com"
ANTHROPIC_VERSION = "2023-06-01"
TIMEOUT = 8.0

# Estados de uma conexão. "recusada" é o servidor respondendo com erro de chave, de endereço ou de formato.
LIGADO = "ligado"
INDISPONIVEL = "indisponivel"
SEM_RESPOSTA = "sem_resposta"
RECUSADA = "recusada"

# Os testes trocam por httpx.MockTransport; em produção fica None.
_transport = None


class ConfigError(ValueError):
    """Dado de conexão inválido. A mensagem vai direto para a tela."""


def normalize_base_url(kind: str, base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if kind == "anthropic":
        base = base or ANTHROPIC_BASE
        if base.endswith("/v1"):
            base = base[: -len("/v1")]
    try:
        parts = urlsplit(base)
        parts.port  # levanta ValueError se a porta for inválida
    except ValueError:
        raise ConfigError("URL base inválida.")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ConfigError("A URL base precisa começar com http:// ou https:// e ter um endereço.")
    if parts.username or parts.password:
        raise ConfigError("Não ponha usuário nem senha na URL. A chave vai no campo Chave.")
    return base


def _models_url(kind: str, base: str) -> str:
    # Na API compatível com OpenAI a URL base já inclui /v1 (ex.: http://host:1234/v1).
    return f"{base}/v1/models" if kind == "anthropic" else f"{base}/models"


def _headers(kind: str, key: str) -> dict:
    headers = {"Accept": "application/json"}
    if kind == "anthropic":
        headers["anthropic-version"] = ANTHROPIC_VERSION
        headers["x-api-key"] = key
    elif key:
        headers["Authorization"] = f"Bearer {key}"
    return headers


def list_models(kind: str, base_url: str, key: str = "") -> tuple[str, str, list[str]]:
    """Consulta os modelos. Devolve (estado, mensagem, modelos); nunca levanta erro de rede."""
    if kind not in KINDS:
        raise ConfigError("Tipo inválido: use openai ou anthropic.")
    base = normalize_base_url(kind, base_url)
    if kind == "anthropic" and not key:
        return RECUSADA, "A API da Anthropic exige chave.", []
    params = {"limit": 100} if kind == "anthropic" else None
    try:
        with httpx.Client(timeout=TIMEOUT, transport=_transport, follow_redirects=False) as client:
            resp = client.get(_models_url(kind, base), headers=_headers(kind, key), params=params)
    except httpx.TimeoutException:
        return SEM_RESPOSTA, "O servidor não respondeu a tempo.", []
    except httpx.HTTPError:
        return INDISPONIVEL, "Não foi possível conectar. Confira o endereço e se o servidor está ligado.", []

    status = resp.status_code
    if status in (401, 403):
        return RECUSADA, "A chave foi recusada ou não tem permissão.", []
    if status == 404:
        return RECUSADA, "Endereço não encontrado. Confira a URL base (a API costuma terminar em /v1).", []
    if status == 429 or status >= 500:
        return INDISPONIVEL, f"O servidor respondeu com erro {status}.", []
    if status >= 400:
        return RECUSADA, f"O servidor recusou o pedido (código {status}).", []
    try:
        data = resp.json()["data"]
        models = sorted({str(item["id"]) for item in data if isinstance(item, dict) and item.get("id")})
    except (ValueError, KeyError, TypeError):
        return RECUSADA, "A resposta não tem a lista de modelos esperada.", []
    return LIGADO, f"{len(models)} modelo(s) disponível(is).", models
