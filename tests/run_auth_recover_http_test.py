#!/usr/bin/env python3
"""
Teste de prova HTTP real para auth/recover endpoints [R11].

Usa fixture FAKE com Docker Compose para validar:
- POST /api/auth/recover/request
- POST /api/auth/recover/confirm
- POST /api/auth/password

Sem autenticação, todos os endpoints são públicos para recuperação.
Comando: python3 tests/run_auth_recover_http_test.py
"""

import subprocess
import json
import time
import sys
import requests
from pathlib import Path

BASE_URL = "http://localhost:8100"
TEST_DATA_DIR = "/tmp/vl-test-auth-http"


def setup_fixtures():
    """Cria arquivos fake de auth e sessions para teste."""
    Path(TEST_DATA_DIR).mkdir(parents=True, exist_ok=True)

    # auth.json com usuário FAKE
    auth_data = {
        "users": {
            "fake_user": {
                "password": "scrypt$16384$8$1$dGVzdC1zYWx0LTE2Ynl0AA==$ZiKVX6OHM9/t7nqUfLhzLHSiQFUvPqJq2L9FxVzKGVo+GiFrM1C5LHWjjCfxvLpCR6DmqZBPNevdUKzUEGLSCA==",
                "must_change_password": False,
                "role": "admin",
                "created_at": 1700000000,
                "password_changed_at": None,
                "authelia_hash": None,
                "language": "pt-BR"
            }
        }
    }

    with open(f"{TEST_DATA_DIR}/auth.json", "w") as f:
        json.dump(auth_data, f)

    # sessions.json vazio
    with open(f"{TEST_DATA_DIR}/sessions.json", "w") as f:
        json.dump({}, f)

    print(f"✓ Fixtures criados em {TEST_DATA_DIR}")


def start_server():
    """Inicia o servidor Rust backend."""
    rust_bin = (
        Path(__file__).parent.parent
        / "backend-rs" / "target" / "release" / "verticelab"
    )

    if not rust_bin.exists():
        print(f"✗ Binário Rust não encontrado: {rust_bin}")
        print("Execute: cargo build --release no diretório backend-rs/")
        sys.exit(1)

    env = {
        "VERTICELAB_AUTH_FILE": f"{TEST_DATA_DIR}/auth.json",
        "VERTICELAB_SESSIONS_FILE": f"{TEST_DATA_DIR}/sessions.json",
    }

    proc = subprocess.Popen(
        [str(rust_bin)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    # Aguarda servidor ficar pronto
    for _ in range(30):
        try:
            requests.get(f"{BASE_URL}/api/health", timeout=1)
            print(f"✓ Servidor iniciado (PID: {proc.pid})")
            return proc
        except:
            time.sleep(0.5)

    print("✗ Servidor não respondeu após 15 segundos")
    sys.exit(1)


def test_recover_request():
    """Teste: POST /api/auth/recover/request com usuário FAKE."""
    print("\n=== Teste 1: POST /api/auth/recover/request ===")
    resp = requests.post(
        f"{BASE_URL}/api/auth/recover/request",
        json={"username": "fake_user"},
    )
    print(f"Status: {resp.status_code}")
    print(f"Response: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")

    assert resp.status_code == 200, f"Esperado 200, recebido {resp.status_code}"
    data = resp.json()
    assert data["status"] == "sent", f"Esperado status='sent', recebido '{data.get('status')}'"
    print("✓ Teste 1 passou")


def test_recover_confirm_invalid():
    """Teste: POST /api/auth/recover/confirm com código inválido (400 esperado)."""
    print("\n=== Teste 2: POST /api/auth/recover/confirm (código inválido) ===")
    resp = requests.post(
        f"{BASE_URL}/api/auth/recover/confirm",
        json={
            "username": "fake_user",
            "code": "999999",
            "new_password": "new_password_456",
        },
    )
    print(f"Status: {resp.status_code}")
    print(f"Response: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")

    assert resp.status_code == 400, f"Esperado 400, recebido {resp.status_code}"
    print("✓ Teste 2 passou")


def test_auth_me_unauthorized():
    """Teste: GET /api/auth/me sem autenticação (401 esperado)."""
    print("\n=== Teste 3: GET /api/auth/me (sem autenticação) ===")
    resp = requests.get(f"{BASE_URL}/api/auth/me")
    print(f"Status: {resp.status_code}")
    print(f"Response: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")

    assert resp.status_code == 401, f"Esperado 401, recebido {resp.status_code}"
    print("✓ Teste 3 passou")


def test_password_change_unauthorized():
    """Teste: POST /api/auth/password sem autenticação (401 esperado)."""
    print("\n=== Teste 4: POST /api/auth/password (sem autenticação) ===")
    resp = requests.post(
        f"{BASE_URL}/api/auth/password",
        json={
            "current": "fake_password_123",
            "new": "new_password_456",
        },
    )
    print(f"Status: {resp.status_code}")
    print(f"Response: {json.dumps(resp.json(), ensure_ascii=False, indent=2)}")

    assert resp.status_code == 401, f"Esperado 401, recebido {resp.status_code}"
    print("✓ Teste 4 passou")


def main():
    """Roda todos os testes."""
    print("=" * 60)
    print("Teste de Prova HTTP Real - Auth Recover [R11]")
    print("=" * 60)

    setup_fixtures()

    print("\n=== Iniciando servidor ===")
    proc = start_server()

    try:
        test_recover_request()
        test_recover_confirm_invalid()
        test_auth_me_unauthorized()
        test_password_change_unauthorized()

        print("\n" + "=" * 60)
        print("✓ Todos os testes passaram!")
        print("=" * 60)
    finally:
        print("\nFinalizando servidor...")
        proc.terminate()
        proc.wait(timeout=5)
        print("✓ Servidor finalizado")


if __name__ == "__main__":
    main()
