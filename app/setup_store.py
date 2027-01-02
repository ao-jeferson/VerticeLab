"""Configuração do assistente de primeiro uso, guardada no Postgres.

A conexão vem de VERTICELAB_DATABASE_URL (definida no compose). Cada chamada abre
e fecha a sua conexão: são poucas gravações e o assistente não é caminho quente.
Reset apaga as linhas da tabela setup_config; o app volta ao assistente.
"""

from __future__ import annotations
import os

import psycopg

DATABASE_URL = os.getenv("VERTICELAB_DATABASE_URL", "")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS setup_config (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
)
"""


def _connect() -> psycopg.Connection:
    if not DATABASE_URL:
        raise RuntimeError("VERTICELAB_DATABASE_URL não definida")
    return psycopg.connect(DATABASE_URL, connect_timeout=5)


def ensure_schema() -> None:
    with _connect() as conn:
        conn.execute(_SCHEMA)


def get_config() -> dict:
    with _connect() as conn:
        rows = conn.execute("SELECT key, value FROM setup_config").fetchall()
    return {key: value for key, value in rows}


def set_config(values: dict) -> None:
    with _connect() as conn:
        for key, value in values.items():
            conn.execute(
                "INSERT INTO setup_config (key, value) VALUES (%s, %s) "
                "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
                (key, value),
            )


def reset() -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM setup_config")


def delete_key(key: str) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM setup_config WHERE key = %s", (key,))
