"""Quem avalia os alertas e envia os avisos: um lado só por vez.

VERTICELAB_AVALIADOR_ALERTAS = "python" (padrão) ou "rust". Qualquer outro valor cai no Python.
Enquanto o Rust não envia os avisos (RUST_PRONTO = False, até o PR 3), escolher "rust" deixaria
o servidor sem alertas. Então o Python continua avaliando e avisa no log.
O Rust confere a mesma regra (backend-rs/src/avaliador.rs) e o fixture tests/fixtures/avaliador_casos.json
prova que, para cada valor, um lado só avalia.
"""

import os

VARIAVEL = "VERTICELAB_AVALIADOR_ALERTAS"
VALORES = ("python", "rust")
PADRAO = "python"
RUST_PRONTO = False  # vira True no PR 3, quando o Rust também envia os avisos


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
