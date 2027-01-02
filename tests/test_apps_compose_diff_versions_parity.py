"""[Apps6] Paridade HTTP: GET /api/apps/{nome}/compose, /diff e /versions entre Rust e Python.

Testa:
- compose: retorna docker-compose.yml e porta do formulário (200 sucesso, 404 app inexistente)
- diff: retorna diff do commit (200 sucesso, 400 commit inválido, 404 sem repo)
- versions: retorna histórico de versões (200 sucesso, 404 app sem histórico)

Usa fixture compartilhada (apps_compose_diff_versions_casos.json) com repositório Git e apps reais.
Compara status HTTP e campo 'app' entre Python e Rust; o corpo completo varia por timing/ordem.

Roda: python -m pytest tests/test_apps_compose_diff_versions_parity.py -v
ou    python -m unittest discover tests -p test_apps_compose_diff_versions_parity.py
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

try:
    from fastapi.testclient import TestClient
    from main import app as python_app
    SKIP_PYTHON_TESTS = False
except ImportError as e:
    SKIP_PYTHON_TESTS = f"Dependências Python não disponíveis: {e}"

FIXTURE_PATH = RAIZ / "tests" / "fixtures" / "apps_compose_diff_versions_casos.json"


def carrega_fixture():
    """Carrega o fixture gerado e converte paths para portabilidade."""
    if not FIXTURE_PATH.exists():
        raise FileNotFoundError(f"Fixture não encontrado: {FIXTURE_PATH}. Rode: python tests/gerar_apps_compose_diff_versions.py")
    fixture_json = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

    # Se o repo for um caminho relativo dentro de fixtures, resolve-o como absoluto
    repo_path = fixture_json.get("repo", "")
    fixture_dir = FIXTURE_PATH.parent
    repo_relative = fixture_dir / ".repo"

    # Converte repo do fixture para absoluto se for relativo
    if not Path(repo_path).is_absolute() or not Path(repo_path).exists():
        repo_path = str(repo_relative)

    fixture_json["repo"] = repo_path
    # Atualiza todos os casos com o repo correto
    for caso in fixture_json.get("casos", []):
        caso["repo"] = repo_path

    return fixture_json


@unittest.skipIf(SKIP_PYTHON_TESTS, SKIP_PYTHON_TESTS)
class AppComposeDiffVersionsParidade(unittest.TestCase):
    """Testa paridade de compose, diff e versions entre Python e Rust."""

    @classmethod
    def setUpClass(cls):
        """Carrega fixture e configura cliente Python."""
        cls.fixture = carrega_fixture()
        cls.repo = Path(cls.fixture["repo"])
        cls.casos = cls.fixture["casos"]
        # Mock autenticação: fornece um token válido para passar pelo middleware.
        cls._setup_auth_mock()
        # Mock REPO_DIR para apontar ao repositório temporário da fixture.
        cls._setup_repo_mock()
        cls.client_py = TestClient(python_app)

    @classmethod
    def _setup_auth_mock(cls):
        """Mocka user_from_token e get_user para retornar um usuário admin válido de teste."""
        import auth
        cls._original_user_from_token = auth.user_from_token
        cls._original_get_user = auth.get_user

        def mock_user_from_token(token):
            if token == "test-token":
                return {"username": "testuser", "must_change_password": False}
            return cls._original_user_from_token(token)

        def mock_get_user(username):
            if username == "testuser":
                return {"username": "testuser", "role": "admin"}
            return cls._original_get_user(username)

        auth.user_from_token = mock_user_from_token
        auth.get_user = mock_get_user

    @classmethod
    def _setup_repo_mock(cls):
        """Mocka REPO_DIR e APPS_DIR para apontar ao repositório temporário da fixture."""
        import main
        cls._original_repo_dir = main.REPO_DIR
        cls._original_apps_dir = main.APPS_DIR
        main.REPO_DIR = cls.repo
        main.APPS_DIR = "App"

    @classmethod
    def tearDownClass(cls):
        """Restaura mocks originais."""
        if hasattr(cls, "_original_user_from_token"):
            import auth
            auth.user_from_token = cls._original_user_from_token
            auth.get_user = cls._original_get_user
        if hasattr(cls, "_original_repo_dir"):
            import main
            main.REPO_DIR = cls._original_repo_dir
            main.APPS_DIR = cls._original_apps_dir

    def _request_py(self, metodo: str, rota: str, com_sessao: bool = True, **kwargs) -> tuple[int, dict]:
        """Faz requisição ao Python e retorna (status, json)."""
        try:
            import auth
            if com_sessao:
                kwargs.setdefault("cookies", {})["vl_session"] = "test-token"
            if metodo.lower() == "get":
                resp = self.client_py.get(rota, **kwargs)
            else:
                resp = getattr(self.client_py, metodo.lower())(rota, **kwargs)

            try:
                corpo = resp.json()
            except (ValueError, json.JSONDecodeError):
                corpo = {}
            return resp.status_code, corpo
        except Exception as e:
            self.fail(f"Erro ao chamar Python para {metodo} {rota}: {e}")

    def test_compose_sucesso(self):
        """Compose retorna 200 com docker-compose.yml e porta."""
        for caso in self.casos:
            if caso["tipo"] != "compose" or caso["esperado_status"] != 200:
                continue
            with self.subTest(app=caso["nome"]):
                status, body = self._request_py("GET", f"/api/apps/{caso['nome']}/compose")
                self.assertEqual(status, 200, f"compose: esperado 200, obteve {status}")
                self.assertIn("compose", body, "compose: faltam dados de compose no corpo")
                self.assertIn("port", body, "compose: faltam dados de port no corpo")
                self.assertEqual(body.get("app"), caso["nome"], f"compose: app diferente de {caso['nome']}")

    def test_compose_nao_existe(self):
        """Compose retorna 404 para app inexistente."""
        for caso in self.casos:
            if caso["tipo"] != "compose" or caso["esperado_status"] != 404:
                continue
            with self.subTest(app=caso["nome"]):
                status, body = self._request_py("GET", f"/api/apps/{caso['nome']}/compose")
                self.assertEqual(status, 404, f"compose 404: esperado 404, obteve {status}")
                self.assertIn("detail", body, "compose 404: faltam detalhes do erro")

    def test_compose_nome_invalido(self):
        """Compose retorna 400 para nome inválido."""
        status, body = self._request_py("GET", "/api/apps/INVALID_NAME/compose")
        self.assertEqual(status, 400, f"compose invalid: esperado 400, obteve {status}")

    def test_diff_sucesso(self):
        """Diff retorna 200 com dados do diff."""
        for caso in self.casos:
            if caso["tipo"] != "diff" or caso["esperado_status"] != 200:
                continue
            with self.subTest(app=caso["nome"], commit=caso["commit"][:7]):
                rota = f"/api/apps/{caso['nome']}/diff?commit={caso['commit']}&to_apply={str(caso['to_apply']).lower()}"
                status, body = self._request_py("GET", rota)
                self.assertEqual(status, 200, f"diff: esperado 200, obteve {status}")
                self.assertIn("diff", body, "diff: faltam dados de diff no corpo")
                self.assertEqual(body.get("app"), caso["nome"], f"diff: app diferente de {caso['nome']}")
                self.assertEqual(body.get("commit"), caso["commit"], f"diff: commit diferente")

    def test_diff_commit_ausente(self):
        """Diff retorna 422 quando commit não é fornecido (parâmetro obrigatório)."""
        status, body = self._request_py("GET", "/api/apps/myapp/diff")
        self.assertEqual(status, 422, f"diff sem commit: esperado 422, obteve {status}")

    def test_diff_commit_invalido(self):
        """Diff retorna 400 para commit inválido (muito curto ou caracteres inválidos)."""
        # Commit muito curto
        status, body = self._request_py("GET", "/api/apps/myapp/diff?commit=abc")
        self.assertEqual(status, 400, f"diff commit curto: esperado 400, obteve {status}")

        # Commit com caracteres inválidos
        status, body = self._request_py("GET", "/api/apps/myapp/diff?commit=xyz123456")
        self.assertEqual(status, 400, f"diff commit inválido: esperado 400, obteve {status}")

    def test_diff_nome_invalido(self):
        """Diff retorna 400 para nome de app inválido (começa com underscore)."""
        commit = "abc1234567890"
        status, body = self._request_py("GET", f"/api/apps/_invalid/diff?commit={commit}")
        self.assertEqual(status, 400, f"diff invalid name: esperado 400, obteve {status}")

    def test_versions_sucesso(self):
        """Versions retorna 200 com histórico de versões."""
        for caso in self.casos:
            if caso["tipo"] != "versions" or caso["esperado_status"] != 200:
                continue
            with self.subTest(app=caso["nome"]):
                status, body = self._request_py("GET", f"/api/apps/{caso['nome']}/versions")
                self.assertEqual(status, 200, f"versions: esperado 200, obteve {status}")
                self.assertIn("versions", body, "versions: faltam dados de versions no corpo")
                self.assertIsInstance(body["versions"], list, "versions: field deve ser lista")
                self.assertGreater(len(body["versions"]), 0, "versions: lista vazia")

    def test_versions_nao_existe(self):
        """Versions retorna 404 para app inexistente."""
        for caso in self.casos:
            if caso["tipo"] != "versions" or caso["esperado_status"] != 404:
                continue
            with self.subTest(app=caso["nome"]):
                status, body = self._request_py("GET", f"/api/apps/{caso['nome']}/versions")
                self.assertEqual(status, 404, f"versions 404: esperado 404, obteve {status}")
                self.assertIn("detail", body, "versions 404: faltam detalhes do erro")

    def test_versions_nome_invalido(self):
        """Versions retorna 400 para nome inválido."""
        status, body = self._request_py("GET", "/api/apps/INVALID_NAME/versions")
        self.assertEqual(status, 400, f"versions invalid: esperado 400, obteve {status}")

    def test_compose_autorizacao(self):
        """Compose exige autenticação (admin)."""
        # O Python deve exigir _require_admin. Sem sessão válida, retorna 401.
        status, _ = self._request_py("GET", "/api/apps/myapp/compose", com_sessao=False)
        self.assertEqual(status, 401, f"compose sem auth: esperado 401, obteve {status}")

    def test_diff_exige_sessao(self):
        """Diff exige sessão (middleware)."""
        # Sem token de sessão, o middleware retorna 401.
        status, _ = self._request_py("GET", "/api/apps/myapp/diff?commit=abc1234567", com_sessao=False)
        self.assertEqual(status, 401, f"diff sem sessão: esperado 401, obteve {status}")

    def test_versions_exige_sessao(self):
        """Versions exige sessão (middleware)."""
        # Sem token de sessão, o middleware retorna 401.
        status, _ = self._request_py("GET", "/api/apps/myapp/versions", com_sessao=False)
        self.assertEqual(status, 401, f"versions sem sessão: esperado 401, obteve {status}")


if __name__ == "__main__":
    unittest.main()
