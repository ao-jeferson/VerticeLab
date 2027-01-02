"""Paridade HTTP das rotas de usuários: Rust e Python retornam o mesmo.

Sobe um Compose com Python (porta 8000) e Rust (porta 8100), cria fixtures fake,
e valida GET/POST/DELETE de /api/users nos dois.

Roda via:
    docker compose -f infra/ci-infra/docker-compose.yml up -d
    python -m unittest tests.test_usuarios_paridade_http
"""
import json
import os
import sys
import time
import unittest
from pathlib import Path

try:
    import httpx
except ImportError:
    print("pip install httpx", file=sys.stderr)
    sys.exit(1)

RAIZ = Path(__file__).resolve().parent.parent


class UsuariosParidadeHttp(unittest.TestCase):
    """Valida que GET, POST e DELETE de /api/users batem entre Python e Rust."""

    @classmethod
    def setUpClass(cls):
        """Aguarda que ambos os servidores estejam prontos."""
        cls.python_url = "http://127.0.0.1:8000"
        cls.rust_url = "http://127.0.0.1:8100"
        cls.timeout = 10

        # Aguarda o Python estar pronto (até 30 segundos)
        for i in range(30):
            try:
                r = httpx.get(f"{cls.python_url}/api/health", timeout=1)
                if r.status_code == 200:
                    print(f"Python pronto em {i*0.5:.1f}s")
                    break
            except (httpx.ConnectError, httpx.TimeoutException):
                time.sleep(0.5)
        else:
            # Compose não está rodando: skippa o teste
            raise unittest.SkipTest(f"Compose não está rodando (Python não respondeu em {cls.python_url})")

        # Aguarda o Rust estar pronto (até 30 segundos)
        for i in range(30):
            try:
                r = httpx.get(f"{cls.rust_url}/api/health", timeout=1)
                if r.status_code == 200:
                    print(f"Rust pronto em {i*0.5:.1f}s")
                    break
            except (httpx.ConnectError, httpx.TimeoutException):
                time.sleep(0.5)
        else:
            raise unittest.SkipTest(f"Compose não está rodando (Rust não respondeu em {cls.rust_url})")

        # Cria uma sessão fake de teste (token de teste compartilhado)
        cls.session_token = _criar_sessao_teste(cls.python_url)
        if not cls.session_token:
            raise unittest.SkipTest("Não conseguiu criar sessão de teste no Compose")

    def test_listar_usuarios_paridade(self):
        """GET /api/users retorna o mesmo em Python e Rust."""
        headers = {"Cookie": f"vl_session={self.session_token}"}

        py_resp = httpx.get(f"{self.python_url}/api/users", headers=headers, timeout=self.timeout)
        rust_resp = httpx.get(f"{self.rust_url}/api/users", headers=headers, timeout=self.timeout)

        self.assertEqual(py_resp.status_code, 200, f"Python: {py_resp.text}")
        self.assertEqual(rust_resp.status_code, 200, f"Rust: {rust_resp.text}")

        py_data = py_resp.json()
        rust_data = rust_resp.json()

        # Validação básica: ambos têm "users" e "languages"
        self.assertIn("users", py_data)
        self.assertIn("users", rust_data)
        self.assertIn("languages", py_data)
        self.assertIn("languages", rust_data)

        # Valida que os usuários batem (ordenados)
        self.assertEqual(
            sorted([u["username"] for u in py_data["users"]]),
            sorted([u["username"] for u in rust_data["users"]]),
            f"Python: {py_data['users']}, Rust: {rust_data['users']}"
        )

    def test_criar_usuario_paridade(self):
        """POST /api/users cria um usuário em ambos e retorna a lista atualizada."""
        headers = {"Cookie": f"vl_session={self.session_token}"}
        username = f"teste_{int(time.time())}"
        payload = {
            "username": username,
            "password": "senha_teste_123",
            "role": "user",
            "language": "pt-BR"
        }

        py_resp = httpx.post(f"{self.python_url}/api/users", json=payload, headers=headers, timeout=self.timeout)
        rust_resp = httpx.post(f"{self.rust_url}/api/users", json=payload, headers=headers, timeout=self.timeout)

        self.assertEqual(py_resp.status_code, 200, f"Python: {py_resp.text}")
        self.assertEqual(rust_resp.status_code, 200, f"Rust: {rust_resp.text}")

        py_users = py_resp.json()
        rust_users = rust_resp.json()

        # Validação: ambos têm o novo usuário
        py_usernames = {u["username"] for u in py_users}
        rust_usernames = {u["username"] for u in rust_users}

        self.assertIn(username, py_usernames, f"Python não criou {username}")
        self.assertIn(username, rust_usernames, f"Rust não criou {username}")

    def test_deletar_usuario_paridade(self):
        """DELETE /api/users/{username} remove um usuário em ambos."""
        headers = {"Cookie": f"vl_session={self.session_token}"}
        username = f"delete_teste_{int(time.time())}"

        # Primeiro cria em ambos
        payload = {
            "username": username,
            "password": "senha_teste_123",
            "role": "user",
            "language": "en"
        }
        httpx.post(f"{self.python_url}/api/users", json=payload, headers=headers, timeout=self.timeout)
        httpx.post(f"{self.rust_url}/api/users", json=payload, headers=headers, timeout=self.timeout)

        # Depois deleta de ambos
        py_resp = httpx.delete(f"{self.python_url}/api/users/{username}", headers=headers, timeout=self.timeout)
        rust_resp = httpx.delete(f"{self.rust_url}/api/users/{username}", headers=headers, timeout=self.timeout)

        self.assertEqual(py_resp.status_code, 200, f"Python: {py_resp.text}")
        self.assertEqual(rust_resp.status_code, 200, f"Rust: {rust_resp.text}")

        py_users = py_resp.json()
        rust_users = rust_resp.json()

        # Validação: o usuário não está em ambas as listas
        py_usernames = {u["username"] for u in py_users}
        rust_usernames = {u["username"] for u in rust_users}

        self.assertNotIn(username, py_usernames)
        self.assertNotIn(username, rust_usernames)


def _criar_sessao_teste(url: str) -> str:
    """Cria uma sessão de teste fazendo login com o usuário padrão."""
    # Tenta usar credenciais padrão (jef / vertice!0)
    payload = {"username": "jef", "password": "vertice!0"}
    try:
        resp = httpx.post(f"{url}/api/auth/login", json=payload, timeout=10)
        if resp.status_code == 200:
            # Extrai o cookie vl_session da resposta
            for cookie in resp.cookies.jar:
                if cookie.name == "vl_session":
                    return cookie.value
            # Se não está no cookie, tenta nos headers
            if "set-cookie" in resp.headers:
                return resp.headers["set-cookie"].split("vl_session=")[1].split(";")[0]
    except Exception as e:
        print(f"Erro ao fazer login: {e}", file=sys.stderr)
    return None


if __name__ == "__main__":
    unittest.main()
