#!/usr/bin/env python3
"""Testa paridade HTTP das rotas de backup entre Python e Rust.

GET /api/app-backups/apps/{name}
POST /api/app-backups/apps/{name}/run
POST /api/app-backups/apps/{name}/restore
PUT /api/app-backups/settings

Roda contra localhost:8001 (Python) e localhost:5000 (Rust).
Dados FALSOS apenas: nenhum backup real, só o esquema de fila e estado.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from urllib.parse import urljoin

try:
    import requests
except ImportError:
    print("ERROR: requests não está instalado. Instale com: pip install requests")
    sys.exit(1)

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

PYTHON_BASE = os.environ.get("VERTICELAB_PYTHON_URL", "http://localhost:8001")
RUST_BASE = os.environ.get("VERTICELAB_RUST_URL", "http://localhost:5000")

# Token fake para testes de sessão
TOKEN_FAKE = "fake-test-token-xyz"
ADMIN_PASSWORD = os.environ.get("VERTICELAB_ADMIN_PASSWORD", "senha_admin_fake_123")


def faz_requisicao(base_url, metodo, caminho, corpo=None, headers=None):
    """Faz requisição HTTP e retorna (status, json, erro)."""
    if headers is None:
        headers = {"Content-Type": "application/json"}

    url = urljoin(base_url, caminho)

    try:
        if metodo.upper() == "GET":
            resp = requests.get(url, headers=headers, timeout=5)
        elif metodo.upper() == "POST":
            resp = requests.post(url, json=corpo, headers=headers, timeout=5)
        elif metodo.upper() == "PUT":
            resp = requests.put(url, json=corpo, headers=headers, timeout=5)
        else:
            raise ValueError(f"Método {metodo} não suportado")

        try:
            json_resp = resp.json()
        except:
            json_resp = None

        return resp.status_code, json_resp, None
    except Exception as e:
        return None, None, str(e)


class BackupSettingsParidade(unittest.TestCase):
    """PUT /api/app-backups/settings: configurações de backup."""

    def test_ambos_retornam_settings_validas(self):
        """Python e Rust retornam settings no mesmo formato."""
        payload = {
            "hour": 2,
            "timezone": "UTC",
            "location": "/mnt/backup",
            "mirror": ""
        }
        headers = {"Content-Type": "application/json"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "PUT", "/api/app-backups/settings", corpo=payload, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "PUT", "/api/app-backups/settings", corpo=payload, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 200
        self.assertEqual(py_status, 200, f"Python retornou {py_status}, esperado 200")
        self.assertEqual(rs_status, 200, f"Rust retornou {rs_status}, esperado 200")

        # Ambos devem retornar settings no mesmo formato
        self.assertIn("settings", py_json)
        self.assertIn("settings", rs_json)
        self.assertEqual(py_json["settings"]["hour"], 2)
        self.assertEqual(rs_json["settings"]["hour"], 2)

    def test_ambos_rejeitam_hora_invalida(self):
        """Python e Rust retornam 400 para hora > 23."""
        payload = {
            "hour": 25,
            "timezone": "UTC",
            "location": "/mnt/backup",
            "mirror": ""
        }
        headers = {"Content-Type": "application/json"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "PUT", "/api/app-backups/settings", corpo=payload, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "PUT", "/api/app-backups/settings", corpo=payload, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400
        self.assertEqual(py_status, 400, f"Python retornou {py_status}, esperado 400")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}, esperado 400")


class BackupDetailParidade(unittest.TestCase):
    """GET /api/app-backups/apps/{name}: detalhe do app com status da fila."""

    def test_app_inexistente_retorna_404_em_ambos(self):
        """Python e Rust retornam 404 para app que não existe."""
        app_name = "app_inexistente_xyz"
        headers = {"Content-Type": "application/json"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "GET", f"/api/app-backups/apps/{app_name}", headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "GET", f"/api/app-backups/apps/{app_name}", headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 404 ou error similar
        self.assertIn(py_status, [404, 400], f"Python retornou {py_status}")
        self.assertIn(rs_status, [404, 400], f"Rust retornou {rs_status}")


class BackupRunRestoreParidade(unittest.TestCase):
    """POST /api/app-backups/apps/{name}/run e /restore: enfileiramento."""

    def test_app_inexistente_retorna_404_no_run(self):
        """Python e Rust retornam 404 para app inexistente no run."""
        app_name = "app_inexistente_xyz"
        headers = {"Content-Type": "application/json"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", f"/api/app-backups/apps/{app_name}/run", headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", f"/api/app-backups/apps/{app_name}/run", headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 404 ou error similar
        self.assertIn(py_status, [404, 400], f"Python retornou {py_status}")
        self.assertIn(rs_status, [404, 400], f"Rust retornou {rs_status}")

    def test_app_inexistente_retorna_404_no_restore(self):
        """Python e Rust retornam 404 para app inexistente no restore."""
        app_name = "app_inexistente_xyz"
        headers = {"Content-Type": "application/json"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", f"/api/app-backups/apps/{app_name}/restore", headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", f"/api/app-backups/apps/{app_name}/restore", headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 404 ou error similar
        self.assertIn(py_status, [404, 400], f"Python retornou {py_status}")
        self.assertIn(rs_status, [404, 400], f"Rust retornou {rs_status}")


if __name__ == "__main__":
    unittest.main()
