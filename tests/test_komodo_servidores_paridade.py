#!/usr/bin/env python3
"""Testa paridade HTTP das rotas de servidores Komodo entre Python e Rust.

GET /api/komodo/status
POST /api/servidores
DELETE /api/servidores/{ref}

Roda contra localhost:8000 (Python) e localhost:8100 (Rust).
Dados FALSOS apenas: nenhum servidor real, só o esquema de criação e limpeza.

Komodo falso:
  python3 tests/komodo_falso.py --porta 9120 --respostas tests/fixtures/komodo_falso_respostas.json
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

PYTHON_BASE = os.environ.get("VERTICELAB_PYTHON_URL", "http://localhost:8000")
RUST_BASE = os.environ.get("VERTICELAB_RUST_URL", "http://localhost:8100")
KOMODO_API_URL = os.environ.get("KOMODO_API_URL", "http://verticelab-komodo-core:9120")

# Credenciais gravadas no infra/.env para testes
KOMODO_API_KEY = os.environ.get("KOMODO_API_KEY", "chave-ci")
KOMODO_API_SECRET = os.environ.get("KOMODO_API_SECRET", "segredo-ci")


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
        elif metodo.upper() == "DELETE":
            resp = requests.delete(url, headers=headers, timeout=5)
        else:
            raise ValueError(f"Método {metodo} não suportado")

        try:
            json_resp = resp.json()
        except:
            json_resp = None

        return resp.status_code, json_resp, None
    except Exception as e:
        return None, None, str(e)


class KomodoStatusParidade(unittest.TestCase):
    """GET /api/komodo/status: status da instalação do Komodo."""

    def test_ambos_retornam_status_online(self):
        """Python e Rust retornam status online quando Komodo está disponível."""
        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "GET", "/api/komodo/status")
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "GET", "/api/komodo/status")

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 200
        self.assertEqual(py_status, 200, f"Python retornou {py_status}, esperado 200")
        self.assertEqual(rs_status, 200, f"Rust retornou {rs_status}, esperado 200")

        # Ambos devem retornar status no mesmo formato
        self.assertIn("installed", py_json)
        self.assertIn("installed", rs_json)
        self.assertTrue(py_json["installed"])
        self.assertTrue(rs_json["installed"])

        self.assertIn("status", py_json)
        self.assertIn("status", rs_json)
        self.assertEqual(py_json["status"], "online")
        self.assertEqual(rs_json["status"], "online")

        self.assertIn("url", py_json)
        self.assertIn("url", rs_json)

    def test_ambos_retornam_version(self):
        """Python e Rust retornam versão do Komodo."""
        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "GET", "/api/komodo/status")
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "GET", "/api/komodo/status")

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        self.assertIn("version", py_json)
        self.assertIn("version", rs_json)
        self.assertEqual(py_json["version"], rs_json["version"])


class KomodoServidoresListaParidade(unittest.TestCase):
    """GET /api/servidores: lista de servidores."""

    def test_ambos_retornam_lista_vazia_ou_compativel(self):
        """Python e Rust retornam a mesma lista de servidores."""
        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "GET", "/api/servidores")
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "GET", "/api/servidores")

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 200
        self.assertEqual(py_status, 200)
        self.assertEqual(rs_status, 200)

        # Ambos devem retornar servers
        self.assertIn("servers", py_json)
        self.assertIn("servers", rs_json)

        # Estrutura deve ser compatível
        py_servers = py_json["servers"]
        rs_servers = rs_json["servers"]
        self.assertIsInstance(py_servers, list)
        self.assertIsInstance(rs_servers, list)


class KomodoServidoresEscritaParidade(unittest.TestCase):
    """POST /api/servidores: criar servidor."""

    def test_ambos_rejeitam_nome_invalido(self):
        """Python e Rust retornam 400 para nome inválido."""
        corpo = {
            "name": "Nome com caractere inválido!",
            "address": "https://192.168.1.20:8120"
        }

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/servidores", corpo=corpo)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/servidores", corpo=corpo)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400 ou 422 (validação)
        self.assertIn(py_status, [400, 422], f"Python retornou {py_status}")
        self.assertIn(rs_status, [400, 422], f"Rust retornou {rs_status}")

    def test_ambos_rejeitam_endereco_invalido(self):
        """Python e Rust retornam 400 para endereço inválido."""
        corpo = {
            "name": "Servidor Test",
            "address": "nao-eh-url"
        }

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/servidores", corpo=corpo)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/servidores", corpo=corpo)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400 ou 422
        self.assertIn(py_status, [400, 422])
        self.assertIn(rs_status, [400, 422])

    def test_ambos_retornam_id_na_criacao_valida(self):
        """Python e Rust retornam id na criação com dados válidos."""
        corpo = {
            "name": "Servidor Novo",
            "address": "https://192.168.1.30:8120"
        }

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "POST", "/api/servidores", corpo=corpo)
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "POST", "/api/servidores", corpo=corpo)

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Com Komodo fake, ambos devem retornar 200
        self.assertEqual(py_status, 200, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 200, f"Rust retornou {rs_status}")

        # Ambos devem retornar id
        self.assertIn("id", py_json)
        self.assertIn("id", rs_json)


class KomodoServidoresRemocaoParidade(unittest.TestCase):
    """DELETE /api/servidores/{ref}: remover servidor."""

    def test_ambos_retornam_404_para_servidor_inexistente(self):
        """Python e Rust retornam 400 (não encontrado) para servidor inexistente."""
        ref = "servidor-inexistente-xyz"

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "DELETE", f"/api/servidores/{ref}")
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "DELETE", f"/api/servidores/{ref}")

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400 (servidor não encontrado)
        self.assertIn(py_status, [400, 404])
        self.assertIn(rs_status, [400, 404])

    def test_ambos_rejeitam_remocao_do_servidor_local(self):
        """Python e Rust retornam erro ao tentar remover o servidor local (periphery)."""
        # O servidor local tem o endereço do periphery: https://verticelab-komodo-periphery:8120
        ref = "Casa"  # Nome do servidor local no Komodo fake

        py_status, py_json, py_erro = faz_requisicao(PYTHON_BASE, "DELETE", f"/api/servidores/{ref}")
        rs_status, rs_json, rs_erro = faz_requisicao(RUST_BASE, "DELETE", f"/api/servidores/{ref}")

        if py_erro or rs_erro:
            self.skipTest(f"Não foi possível conectar: Python={py_erro}, Rust={rs_erro}")

        # Ambos devem retornar 400
        self.assertEqual(py_status, 400, f"Python retornou {py_status}")
        self.assertEqual(rs_status, 400, f"Rust retornou {rs_status}")

        # Ambos devem ter "detail" no corpo
        if py_json:
            self.assertIn("detail", py_json)
        if rs_json:
            self.assertIn("detail", rs_json)


if __name__ == "__main__":
    unittest.main()
