"""Grava uma configuração de teste no banco indicado por VERTICELAB_DATABASE_URL, pelo setup_store REAL,
lê de volta e grava tests/fixtures/setup_config_casos.json. Só valores falsos. Não use banco real.
Rodar: VERTICELAB_DATABASE_URL=postgres://... python3 scripts/gera-fixture-setup-config.py
"""
import json
import os
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import setup_store  # noqa: E402

url = os.environ.get("VERTICELAB_DATABASE_URL", "")
if not url or "5432" in url:
    raise SystemExit("defina VERTICELAB_DATABASE_URL para um banco de TESTE (não o de produção)")
setup_store.DATABASE_URL = url

valores = {"domain": "exemplo.com", "exposure": "direct", "acme_email": "ci@exemplo.com", "cloudflare_tunnel_token": ""}
with setup_store._connect() as conn:
    conn.execute(setup_store._SCHEMA)
    conn.execute("DELETE FROM setup_config")
setup_store.set_config(valores)
lido = setup_store.get_config()
destino = RAIZ / "tests" / "fixtures" / "setup_config_casos.json"
destino.write_text(json.dumps({"gravado": valores, "lido": lido}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado:", destino, "chaves:", sorted(lido))
