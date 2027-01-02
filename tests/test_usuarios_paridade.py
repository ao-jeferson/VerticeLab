"""Paridade HTTP dos endpoints /api/users (GET, POST, DELETE).

Teste real contra servidor Rust rodando em http://127.0.0.1:8100.
Usa usuário FAKE descartável (nunca credencial real).

Roda: VERTICELAB_USUARIOS_INTEGRACAO_URL=http://127.0.0.1:8100 python3 -m unittest tests.test_usuarios_paridade -v
"""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import http.client
import urllib.request
import urllib.error

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import auth  # noqa: E402


def hash_password(password: str) -> str:
    """Hash de senha compatível com Rust (scrypt)."""
    return auth.hash_password(password)


def criar_sessao_token(usuario: str) -> str:
    """Cria um token de sessão válido para o usuário."""
    return f"token-test-{usuario}"


def hash_sessao_token(token: str) -> str:
    """Hash SHA256 do token para gravação em sessions.json."""
    return hashlib.sha256(token.encode()).hexdigest()


@unittest.skipUnless(
    os.environ.get("VERTICELAB_USUARIOS_INTEGRACAO_URL"),
    "Requer servidor Rust rodando: aponte VERTICELAB_USUARIOS_INTEGRACAO_URL (ex.: http://127.0.0.1:8100)",
)
class UsuariosParidadeHTTP(unittest.TestCase):
    """Testa integração dos endpoints /api/users contra o Rust."""

    @classmethod
    def setUpClass(cls):
        """Cria ambiente de teste com auth.json e sessions.json temporários."""
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmpdir.name)
        cls.data_dir = str(cls.base)

        # Usuário FAKE admin para testes (descartável, nunca real)
        cls.admin_user = "test_admin_fake"
        cls.admin_password = "TestPassword123!Fake"
        cls.admin_token = criar_sessao_token(cls.admin_user)

        # Usuário FAKE comum para testes
        cls.user_user = "test_user_fake"
        cls.user_password = "UserPassword456!Fake"

        # Cria auth.json com usuários de teste
        auth_data = {
            "users": {
                cls.admin_user: {
                    "password": hash_password(cls.admin_password),
                    "role": "admin",
                    "must_change_password": False,
                    "created_at": "2026-01-02T00:00:00Z",
                    "language": "pt-BR",
                },
                cls.user_user: {
                    "password": hash_password(cls.user_password),
                    "role": "user",
                    "must_change_password": False,
                    "created_at": "2026-01-02T00:00:00Z",
                    "language": "en",
                },
            }
        }
        cls.auth_file = cls.base / "auth.json"
        cls.auth_file.write_text(json.dumps(auth_data, indent=2))

        # Cria sessions.json com sessão válida para o admin (TTL = 30 dias em Unix)
        ttl_seconds = 30 * 24 * 3600
        expiry_time = 9999999999  # Data bem no futuro (ano 2286)
        sessions_data = {
            hash_sessao_token(cls.admin_token): [cls.admin_user, expiry_time],
        }
        cls.sessions_file = cls.base / "sessions.json"
        cls.sessions_file.write_text(json.dumps(sessions_data))

        # URL base do servidor Rust de teste
        cls.base_url = os.environ["VERTICELAB_USUARIOS_INTEGRACAO_URL"].rstrip("/")

        # Configura variáveis de ambiente para o servidor ler
        os.environ["VERTICELAB_AUTH_FILE"] = str(cls.auth_file)
        os.environ["VERTICELAB_SESSIONS_FILE"] = str(cls.sessions_file)
        os.environ["VERTICELAB_DATA_DIR"] = cls.data_dir

    @classmethod
    def tearDownClass(cls):
        """Limpa ambiente de teste."""
        cls.tmpdir.cleanup()
        for var in ["VERTICELAB_AUTH_FILE", "VERTICELAB_SESSIONS_FILE", "VERTICELAB_DATA_DIR"]:
            if var in os.environ:
                del os.environ[var]

    def _http_request(self, method: str, path: str, json_body=None, cookie=None):
        """Faz requisição HTTP e retorna (status, headers, body_json)."""
        url = f"{self.base_url}{path}"
        headers = {"Content-Type": "application/json"}

        if cookie:
            headers["Cookie"] = f"vl_session={cookie}"

        body_data = None
        if json_body is not None:
            body_data = json.dumps(json_body).encode()

        req = urllib.request.Request(url, data=body_data, method=method, headers=headers)

        try:
            with urllib.request.urlopen(req) as resp:
                resp_body = resp.read().decode("utf-8")
                try:
                    resp_json = json.loads(resp_body)
                except json.JSONDecodeError:
                    resp_json = {"raw": resp_body}
                return resp.status, dict(resp.headers), resp_json
        except urllib.error.HTTPError as e:
            resp_body = e.read().decode("utf-8")
            try:
                resp_json = json.loads(resp_body)
            except json.JSONDecodeError:
                resp_json = {"raw": resp_body}
            return e.code, dict(e.headers), resp_json

    def test_get_usuarios_sem_sessao_retorna_401(self):
        """GET /api/users sem sessão válida retorna 401."""
        status, headers, body = self._http_request("GET", "/api/users")
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")
        self.assertIn("detail", body, "Deve ter campo 'detail' na resposta")

    def test_get_usuarios_com_sessao_valida(self):
        """GET /api/users com sessão válida retorna 200 e lista de usuários."""
        status, headers, body = self._http_request("GET", "/api/users", cookie=self.admin_token)
        self.assertEqual(status, 200, f"Esperado 200, obteve {status}")
        self.assertIn("users", body, "Deve ter campo 'users'")
        self.assertIsInstance(body["users"], list, "'users' deve ser lista")
        self.assertIn("languages", body, "Deve ter campo 'languages'")
        self.assertIsInstance(body["languages"], list, "'languages' deve ser lista")

        # Verifica se os usuários de teste estão presentes
        users = body["users"]
        usernames = [u.get("username") for u in users]
        self.assertIn(self.admin_user, usernames)
        self.assertIn(self.user_user, usernames)

    def test_post_usuario_sem_sessao_retorna_401(self):
        """POST /api/users sem sessão válida retorna 401."""
        status, headers, body = self._http_request(
            "POST",
            "/api/users",
            json_body={"username": "novo", "password": "NewPass123"},
        )
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")

    def test_post_usuario_como_nao_admin_retorna_403(self):
        """POST /api/users como usuário não-admin retorna 403."""
        user_token = criar_sessao_token(self.user_user)
        hash_token = hash_sessao_token(user_token)
        ttl = 9999999999

        # Cria sessão para usuário comum
        current_sessions = json.loads(self.sessions_file.read_text())
        current_sessions[hash_token] = [self.user_user, ttl]
        self.sessions_file.write_text(json.dumps(current_sessions))

        status, headers, body = self._http_request(
            "POST",
            "/api/users",
            json_body={"username": "novo_user", "password": "NewPass123"},
            cookie=user_token,
        )
        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")
        self.assertIn("detail", body)

    def test_post_usuario_como_admin_cria_usuario(self):
        """POST /api/users como admin cria novo usuário e retorna lista atualizada."""
        novo_user = "test_novo_fake"
        novo_pass = "NovoPass789!Fake"

        status, headers, body = self._http_request(
            "POST",
            "/api/users",
            json_body={
                "username": novo_user,
                "password": novo_pass,
                "role": "user",
                "language": "en",
            },
            cookie=self.admin_token,
        )
        self.assertEqual(status, 200, f"Esperado 200, obteve {status} - {body}")
        self.assertIsInstance(body, list, "Resposta deve ser lista de usuários")

        usernames = [u.get("username") for u in body]
        self.assertIn(novo_user, usernames, f"Novo usuário '{novo_user}' deve estar na lista")

        # Verifica que o usuário foi salvo em auth.json
        auth_content = json.loads(self.auth_file.read_text())
        self.assertIn(novo_user, auth_content["users"], "Usuário deve estar em auth.json")
        self.assertEqual(auth_content["users"][novo_user]["role"], "user")
        self.assertEqual(auth_content["users"][novo_user]["language"], "en")

    def test_delete_usuario_sem_sessao_retorna_401(self):
        """DELETE /api/users/{} sem sessão válida retorna 401."""
        status, headers, body = self._http_request("DELETE", "/api/users/test_user")
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")

    def test_delete_usuario_como_nao_admin_retorna_403(self):
        """DELETE /api/users/{} como não-admin retorna 403."""
        user_token = criar_sessao_token("test_nao_admin")
        hash_token = hash_sessao_token(user_token)
        ttl = 9999999999

        # Cria sessão para usuário comum
        current_sessions = json.loads(self.sessions_file.read_text())
        current_sessions[hash_token] = [self.user_user, ttl]
        self.sessions_file.write_text(json.dumps(current_sessions))

        status, headers, body = self._http_request(
            "DELETE",
            f"/api/users/{self.user_user}",
            cookie=user_token,
        )
        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")

    def test_delete_usuario_como_admin(self):
        """DELETE /api/users/{} como admin remove usuário."""
        # Primeiro cria um usuário para deletar
        usuario_temp = "test_delete_me_fake"
        temp_pass = "TempPass123!Fake"

        # Cria o usuário
        create_status, _, _ = self._http_request(
            "POST",
            "/api/users",
            json_body={
                "username": usuario_temp,
                "password": temp_pass,
                "role": "user",
            },
            cookie=self.admin_token,
        )
        self.assertEqual(create_status, 200)

        # Deleta o usuário
        status, headers, body = self._http_request(
            "DELETE",
            f"/api/users/{usuario_temp}",
            cookie=self.admin_token,
        )
        self.assertEqual(status, 200, f"Esperado 200, obteve {status} - {body}")
        self.assertIsInstance(body, list, "Resposta deve ser lista de usuários")

        usernames = [u.get("username") for u in body]
        self.assertNotIn(usuario_temp, usernames, f"Usuário deletado não deve estar na lista")

        # Verifica que foi removido de auth.json
        auth_content = json.loads(self.auth_file.read_text())
        self.assertNotIn(usuario_temp, auth_content["users"])

    def test_delete_usuario_nao_encontrado_retorna_404(self):
        """DELETE /api/users/{username} com username inexistente retorna 404."""
        status, headers, body = self._http_request(
            "DELETE",
            "/api/users/usuario_que_nao_existe_fake",
            cookie=self.admin_token,
        )
        self.assertEqual(status, 404, f"Esperado 404, obteve {status}")
        self.assertIn("detail", body)

    def test_ciclo_completo_usuarios(self):
        """Teste completo: listar, criar, listar novamente, deletar, listar."""
        # 1. Lista inicial
        status1, _, body1 = self._http_request("GET", "/api/users", cookie=self.admin_token)
        self.assertEqual(status1, 200)
        inicial_count = len(body1.get("users", []))

        # 2. Cria novo usuário
        novo_user = "test_ciclo_fake"
        status2, _, body2 = self._http_request(
            "POST",
            "/api/users",
            json_body={"username": novo_user, "password": "CicloPass123!Fake"},
            cookie=self.admin_token,
        )
        self.assertEqual(status2, 200)
        self.assertEqual(len(body2), inicial_count + 1)

        # 3. Lista novamente
        status3, _, body3 = self._http_request("GET", "/api/users", cookie=self.admin_token)
        self.assertEqual(status3, 200)
        self.assertEqual(len(body3.get("users", [])), inicial_count + 1)

        # 4. Deleta o usuário
        status4, _, body4 = self._http_request(
            "DELETE",
            f"/api/users/{novo_user}",
            cookie=self.admin_token,
        )
        self.assertEqual(status4, 200)
        self.assertEqual(len(body4), inicial_count)


if __name__ == "__main__":
    unittest.main()
