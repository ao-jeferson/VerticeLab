"""Chaves e credenciais do VerticeLab, em Configuração > Variáveis > Chaves e credenciais.

Os valores ficam no Postgres (tabela setup_config), nunca no Git. O token do GitHub continua na
própria chave `github_token`, que o assistente já usa, então nada precisa migrar. Outras credenciais
ficam em `cred:<nome>`, com os dados de cada uma (rótulo, quem alterou e quando) em `credmeta:<nome>`.
Nenhuma função daqui escreve o valor em log. Quem devolve valores é só o `reveal`, e a API só o chama
depois de o administrador digitar a própria senha.
"""

from __future__ import annotations
import json
import re
import time

import setup_store as setupdb

# Credenciais que o VerticeLab já usa. A chave do banco é o próprio nome, para não quebrar o que já funciona.
BUILTIN = {
    "github_token": {
        "label": "Token do GitHub",
        "hint": "Acesso ao repositório de apps e à GitOps. Também vai para o infra/.env.",
    },
    # Chaves da IA (IA 4). Nunca são mostradas depois de salvas: só dá para trocar ou limpar.
    "ia_openai": {
        "label": "Chave da IA (provedor compatível com OpenAI)",
        "hint": "Usada pelo assistente de IA, desligado por padrão. Não é mostrada depois de salva.",
    },
    "ia_claude": {
        "label": "Chave da IA (Anthropic Claude)",
        "hint": "Usada pelo assistente de IA, desligado por padrão. Não é mostrada depois de salva.",
    },
}

# Valores que nunca saem pela API, nem depois de confirmar a senha do administrador.
NEVER_REVEAL = {"ia_openai", "ia_claude"}

NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
LABEL_MAX = 80
VALUE_MAX = 4096


def _value_key(name: str) -> str:
    return name if name in BUILTIN else f"cred:{name}"


def _meta_key(name: str) -> str:
    return f"credmeta:{name}"


def _meta(cfg: dict, name: str) -> dict:
    try:
        return json.loads(cfg.get(_meta_key(name), "") or "{}")
    except json.JSONDecodeError:
        return {}


def _custom_names(cfg: dict) -> list[str]:
    prefix = "credmeta:"
    names = {key[len(prefix):] for key in cfg if key.startswith(prefix)}
    return sorted(name for name in names if name not in BUILTIN)


def check_name(name: str) -> None:
    """Ou a credencial é uma das embutidas, ou o nome novo segue o padrão. Sem isso, não grava."""
    if name not in BUILTIN and not NAME_RE.match(name):
        raise ValueError("Nome inválido: use letras minúsculas, números e _ (3 a 41 caracteres).")


def validate(name: str, value: str, label: str) -> str:
    """Valida antes de gravar e devolve o valor sem espaços nas pontas."""
    check_name(name)
    if len(label) > LABEL_MAX:
        raise ValueError(f"Rótulo com mais de {LABEL_MAX} caracteres.")
    value = value.strip()
    if len(value) > VALUE_MAX or "\n" in value or "\r" in value:
        raise ValueError("Valor inválido: uma linha só, até 4096 caracteres.")
    return value


def list_items() -> list[dict]:
    """Nomes, rótulos e situação. Nunca inclui o valor."""
    cfg = setupdb.get_config()
    items = []
    for name in list(BUILTIN) + _custom_names(cfg):
        builtin = name in BUILTIN
        meta = _meta(cfg, name)
        items.append({
            "name": name,
            "label": BUILTIN[name]["label"] if builtin else meta.get("label") or name,
            "hint": BUILTIN[name]["hint"] if builtin else "",
            "custom": not builtin,
            "has_value": bool(cfg.get(_value_key(name), "").strip()),
            "reveal_allowed": name not in NEVER_REVEAL,
            "updated_at": meta.get("updated_at", ""),
            "updated_by": meta.get("updated_by", ""),
        })
    return items


def reveal(name: str) -> str:
    """Valor salvo. Só a API chama, depois de conferir a senha do administrador."""
    check_name(name)
    if name in NEVER_REVEAL:
        raise ValueError("Esta chave não é mostrada depois de salva. Troque o valor se precisar.")
    return setupdb.get_config().get(_value_key(name), "")


def save(name: str, value: str, label: str, actor: str) -> dict:
    """Grava ou troca o valor. Valor vazio apaga o valor e mantém a credencial na lista."""
    cfg = setupdb.get_config()
    if name not in BUILTIN and name not in _custom_names(cfg) and not label.strip():
        label = name
    meta = _meta(cfg, name)
    if name not in BUILTIN:
        meta["label"] = label.strip() or meta.get("label") or name
    meta["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    meta["updated_by"] = actor
    setupdb.set_config({_meta_key(name): json.dumps(meta, ensure_ascii=False)})
    if value:
        setupdb.set_config({_value_key(name): value})
    else:
        setupdb.delete_key(_value_key(name))
    return meta


def delete(name: str) -> None:
    """Apaga uma credencial criada pelo painel. As embutidas só se limpam, não somem."""
    if name in BUILTIN:
        raise ValueError("Credencial embutida: só é possível limpar o valor.")
    check_name(name)
    setupdb.delete_key(_value_key(name))
    setupdb.delete_key(_meta_key(name))
