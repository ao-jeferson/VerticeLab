#!/usr/bin/env python3
"""Testa paridade HTTP das 3 rotas usuarios-IA entre Python e Rust.

GET /api/notifications/push/key
POST /api/notifications/push/subscribe
POST /api/credentials/{name}/reveal

Rodas contra localhost:8001 (Python) e localhost:5000 (Rust).
Dados FALSOS apenas: endpoints fake, senhas fake, credenciais fake.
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

# Token fake para testes de sessão (precisa estar no sistema)
TOKEN_FAKE = "fake-test-token-xyz"
ADMIN_PASSWORD = os.environ.get("VERTICELAB_ADMIN_PASSWORD", "senha_admin_fake_123")

CASOS = json.loads((RAIZ / "tests" / "fixtures" / "usuarios_ia_casos.json").read_text(encoding="utf-8"))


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
        else:
            raise ValueError(f"Método {metodo} não suportado")

        try:
            json_resp = resp.json()
        except:
            json_resp = None

        return resp.status_code, json_resp, None
    except Exception as e:
        return None, None, str(e)


class PushKeyParidade(unittest.TestCase):
    """GET /api/notifications/push/key: chave VAPID pública."""

    def test_ambos_retornam_chave(self):
        """Python e Rust retornam public_key válida."""
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "GET", "/api/notifications/push/key", headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "GET", "/api/notifications/push/key", headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 200
        self.assertEqual(py_status, 200, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 200, f"Rust retornou {rs_status}")

        # Ambos devem ter public_key
        self.assertIn("public_key", py_json)
        self.assertIn("public_key", rs_json)

        # Ambas devem ser strings não-vazias e em base64url
        self.assertIsInstance(py_json["public_key"], str)
        self.assertIsInstance(rs_json["public_key"], str)
        self.assertGreater(len(py_json["public_key"]), 0)
        self.assertGreater(len(rs_json["public_key"]), 0)


class PushSubscribeParidade(unittest.TestCase):
    """POST /api/notifications/push/subscribe: registra subscription."""

    def test_subscribe_valido_aceito(self):
        """Endpoint válido é aceito por ambos."""
        corpo = CASOS["push_subscribe"]["casos"][0]["corpo"]
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/notifications/push/subscribe", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/notifications/push/subscribe", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 200
        self.assertEqual(py_status, 200, f"Python retornou {py_status}: {py_json}")
        self.assertEqual(rs_status, 200, f"Rust retornou {rs_status}: {rs_json}")

        # Ambos devem retornar {"status": "ok"}
        self.assertEqual(py_json, {"status": "ok"})
        self.assertEqual(rs_json, {"status": "ok"})

    def test_subscribe_endpoint_vazio_rejeitado(self):
        """Endpoint vazio é rejeitado com 400."""
        corpo = {"endpoint": ""}
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/notifications/push/subscribe", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/notifications/push/subscribe", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400
        self.assertEqual(py_status, 400, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}")


class CredentialsRevealParidade(unittest.TestCase):
    """POST /api/credentials/{name}/reveal: revela credencial com senha."""

    def test_ia_openai_bloqueada(self):
        """ia_openai nunca pode ser revelada."""
        corpo = {"password": ADMIN_PASSWORD}
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/credentials/ia_openai/reveal", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/credentials/ia_openai/reveal", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400: chave da IA nunca é revelada
        self.assertEqual(py_status, 400, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}")

    def test_ia_claude_bloqueada(self):
        """ia_claude nunca pode ser revelada."""
        corpo = {"password": ADMIN_PASSWORD}
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/credentials/ia_claude/reveal", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/credentials/ia_claude/reveal", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400: chave da IA nunca é revelada
        self.assertEqual(py_status, 400, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}")

    def test_senha_errada(self):
        """Senha incorreta retorna 403."""
        corpo = {"password": "senha_errada_xyz"}
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/credentials/test_fake_cred/reveal", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/credentials/test_fake_cred/reveal", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 403
        self.assertEqual(py_status, 403, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 403, f"Rust retornou {rs_status}")


class AiConnectionsCreateParidade(unittest.TestCase):
    """POST /api/ai/connections: cria conexão de IA."""

    def test_create_sem_nome(self):
        """Sem nome retorna 400."""
        corpo = CASOS["ai_connections_create"]["casos"][2]["corpo"]
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/ai/connections", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/ai/connections", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        self.assertEqual(py_status, 400, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}")

    def test_create_kind_invalido(self):
        """Kind inválido retorna 400."""
        corpo = CASOS["ai_connections_create"]["casos"][3]["corpo"]
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/ai/connections", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/ai/connections", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        self.assertEqual(py_status, 400, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}")


class AiConnectionsUpdateParidade(unittest.TestCase):
    """PUT /api/ai/connections/{conn_id}: atualiza conexão de IA."""

    def test_update_nao_encontrada(self):
        """Conexão inexistente retorna 404."""
        corpo = CASOS["ai_connections_update"]["casos"][1]["corpo"]
        conn_id = CASOS["ai_connections_update"]["casos"][1]["conn_id"]
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "PUT", f"/api/ai/connections/{conn_id}", corpo=corpo, headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "PUT", f"/api/ai/connections/{conn_id}", corpo=corpo, headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        self.assertEqual(py_status, 404, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 404, f"Rust retornou {rs_status}")


class AiConnectionsDeleteParidade(unittest.TestCase):
    """DELETE /api/ai/connections/{conn_id}: deleta conexão de IA."""

    def test_delete_nao_encontrada(self):
        """Deletar conexão inexistente retorna 404."""
        conn_id = CASOS["ai_connections_delete"]["casos"][1]["conn_id"]
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "DELETE", f"/api/ai/connections/{conn_id}", headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "DELETE", f"/api/ai/connections/{conn_id}", headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        self.assertEqual(py_status, 404, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 404, f"Rust retornou {rs_status}")


class AiConnectionsCheckParidade(unittest.TestCase):
    """POST /api/ai/connections/{conn_id}/check: testa conexão de IA."""

    def test_check_nao_encontrada(self):
        """Conexão inexistente retorna 404."""
        conn_id = CASOS["ai_connections_check"]["casos"][0]["conn_id"]
        headers = {"Authorization": f"Bearer {TOKEN_FAKE}"}

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", f"/api/ai/connections/{conn_id}/check", headers=headers)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", f"/api/ai/connections/{conn_id}/check", headers=headers)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        self.assertEqual(py_status, 404, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 404, f"Rust retornou {rs_status}")


if __name__ == "__main__":
    print(f"Testando paridade HTTP entre:")
    print(f"  Python: {PYTHON_BASE}")
    print(f"  Rust:   {RUST_BASE}")
    print()
    unittest.main(verbosity=2)
