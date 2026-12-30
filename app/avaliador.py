"""Quem avalia os alertas e envia os avisos: um lado só por vez.

VERTICELAB_AVALIADOR_ALERTAS = "python" (padrão) ou "rust". Qualquer outro valor cai no Python.
O Rust confere a mesma regra (backend-rs/src/avaliador.rs) e o fixture tests/fixtures/avaliador_casos.json
prova que, para cada valor, exatamente um dos dois lados avalia.
"""

import os

VARIAVEL = "VERTICELAB_AVALIADOR_ALERTAS"
VALORES = ("python", "rust")
PADRAO = "python"


def escolhido(valor: str | None) -> str:
    texto = (valor or "").strip().lower()
    return texto if texto in VALORES else PADRAO


def python_avalia(valor: str | None = None) -> bool:
    if valor is None:
        valor = os.getenv(VARIAVEL)
    return escolhido(valor) == "python"
