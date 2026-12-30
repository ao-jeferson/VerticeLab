"""Lado Python da comparação ao vivo das rotas: main._build_routes contra a API do Traefik falsa.

Precisa de tests/servidor_traefik_falso.py rodando na porta 18080. A saúde das rotas vai a hosts que não
resolvem (.invalid): os dois lados têm de dar ok false e código 0 pelo mesmo caminho de erro.
"""
import asyncio
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
os.environ["TRAEFIK_API_URL"] = "http://127.0.0.1:18080"
os.environ["DOMAIN"] = "teste.invalid"
import main  # noqa: E402


if __name__ == "__main__":
    resultado = asyncio.run(main._build_routes())
    rotas = sorted(
        ({"name": r["name"], "url": r["url"], "ok": r["ok"], "http_code": r["http_code"]} for r in resultado["routes"]),
        key=lambda r: r["name"],
    )
    print(json.dumps({"routes": rotas, "error": resultado.get("error")}, sort_keys=True))
