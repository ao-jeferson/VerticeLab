"""Quem avalia os alertas e envia os avisos: um lado só por vez.

VERTICELAB_AVALIADOR_ALERTAS = "python" (padrão) ou "rust". Qualquer outro valor cai no Python.
Com RUST_PRONTO = True o Rust envia os avisos, e escolher "rust" tira o Python da avaliação. O padrão continua sendo
"python". Testado ao vivo na troca (tests/troca_avaliador_ao_vivo.sh): um aviso por container, sem repetir nem faltar.
O Rust confere a mesma regra (backend-rs/src/avaliador.rs) e o fixture tests/fixtures/avaliador_casos.json
prova que, para cada valor, um lado só avalia.
"""
from __future__ import annotations


from __future__ import annotations
import os

VARIAVEL = "VERTICELAB_AVALIADOR_ALERTAS"
VALORES = ("python", "rust")
PADRAO = "python"
RUST_PRONTO = True  # o Rust envia os avisos e já laça a avaliação quando escolhido


def escolhido(valor: str | None) -> str:
    texto = (valor or "").strip().lower()
    return texto if texto in VALORES else PADRAO


def python_avalia(valor: str | None = None) -> bool:
    if valor is None:
        valor = os.getenv(VARIAVEL)
    return escolhido(valor) == "python" or not RUST_PRONTO


def aviso(valor: str | None = None) -> str | None:
    if valor is None:
        valor = os.getenv(VARIAVEL)
    if escolhido(valor) == "rust" and not RUST_PRONTO:
        return "[alertas] VERTICELAB_AVALIADOR_ALERTAS=rust ainda não envia avisos; o Python continua avaliando."
    return None
