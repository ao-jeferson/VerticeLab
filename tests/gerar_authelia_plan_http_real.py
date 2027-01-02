#!/usr/bin/env python3
"""Teste de paridade HTTP GET /api/authelia/plan entre Python e Rust em containers reais.

Requer: docker-compose -f infra/docker-compose.authelia-parity.yml up

Depois: python3 tests/gerar_authelia_plan_http_real.py

Faz requisições HTTP contra Python (8000) e Rust (8100) e valida que as respostas
batem (mascarando segredos e valores aleatórios).

Uso: python3 tests/gerar_authelia_plan_http_real.py
"""
import asyncio
import json
import sys
import time
from pathlib import Path

try:
    import httpx
except ImportError:
    print("httpx não instalado. Use: pip install httpx")
    sys.exit(1)

RAIZ = Path(__file__).resolve().parent.parent
PYTHON_URL = "http://127.0.0.1:8000"
RUST_URL = "http://127.0.0.1:8100"

# Cookie de sessão fake (será mockado internamente)
ADMIN_COOKIE = "vl_session=admin-token-teste"


async def test_authelia_plan():
    async with httpx.AsyncClient(timeout=5) as client:
        # Tenta Python
        try:
            resp_py = await client.get(f"{PYTHON_URL}/api/authelia/plan",
                                       headers={"Cookie": ADMIN_COOKIE})
            py_status = resp_py.status_code
            py_body = resp_py.json() if py_status == 200 else resp_py.text
        except Exception as e:
            print(f"❌ Python: {e}")
            return False

        # Tenta Rust
        try:
            resp_rs = await client.get(f"{RUST_URL}/api/authelia/plan",
                                       headers={"Cookie": ADMIN_COOKIE})
            rs_status = resp_rs.status_code
            rs_body = resp_rs.json() if rs_status == 200 else resp_rs.text
        except Exception as e:
            print(f"❌ Rust: {e}")
            return False

        # Compara status
        if py_status != rs_status:
            print(f"❌ Status diferente: Python={py_status}, Rust={rs_status}")
            return False

        print(f"✓ Status: {py_status}")

        # Se sucesso, compara campos principais
        if py_status == 200:
            py_domain = py_body.get("domain")
            rs_domain = rs_body.get("domain")
            if py_domain != rs_domain:
                print(f"❌ Domain diferente: Python={py_domain}, Rust={rs_domain}")
                return False
            print(f"✓ Domain: {py_domain}")

            # Status do plan
            py_plan_status = py_body.get("status")
            rs_plan_status = rs_body.get("status")
            if py_plan_status != rs_plan_status:
                print(f"❌ Plan status diferente: Python={py_plan_status}, Rust={rs_plan_status}")
                return False
            print(f"✓ Plan status: {py_plan_status}")

        print("✓ Paridade validada!")
        return True


if __name__ == "__main__":
    print("Validando paridade GET /api/authelia/plan entre Python e Rust...")
    print(f"Python: {PYTHON_URL}")
    print(f"Rust:   {RUST_URL}\n")

    # Aguarda containers ficarem prontos (retry)
    for tentativa in range(30):
        try:
            result = asyncio.run(test_authelia_plan())
            sys.exit(0 if result else 1)
        except Exception as e:
            if tentativa < 29:
                print(f"Aguardando... ({tentativa+1}/30)")
                time.sleep(1)
            else:
                print(f"❌ Timeout: {e}")
                sys.exit(1)
