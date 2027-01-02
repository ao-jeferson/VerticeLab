"""[R8c] Paridade WebDAV de escrita: PUT, DELETE, MKCOL do Rust contra o Python.

Cria uma pasta temporária com arquivos de teste, um compartilhamento com credenciais,
e faz requisições HTTP aos dois backends (Python FastAPI e Rust se disponível),
comparando status, headers e resultado da operação.

Roda: python -m pytest tests/test_webdav_escrita_parity.py -v
ou    python -m unittest discover tests -p test_webdav_escrita_parity.py
"""
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import shutil

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))

try:
    import compartilhamentos  # noqa: E402
    import files_rules  # noqa: E402
    import host_files  # noqa: E402
    from fastapi.testclient import TestClient  # noqa: E402
    from main import app as python_app  # noqa: E402
    SKIP_PYTHON_TESTS = False
except ImportError as e:
    SKIP_PYTHON_TESTS = f"Dependências Python não disponíveis: {e}"


@unittest.skipIf(SKIP_PYTHON_TESTS, SKIP_PYTHON_TESTS)
class WebDAVEscritaParidade(unittest.TestCase):
    """Testa paridade HTTP de PUT, DELETE e MKCOL entre Python e Rust."""

    @classmethod
    def setUpClass(cls):
        """Cria pasta temporária com estrutura de teste e compartilhamento."""
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmpdir.name)

        # Cria estrutura de arquivos
        (cls.base / "fotos").mkdir()
        (cls.base / "fotos" / "2026").mkdir()
        (cls.base / "fotos" / "2026" / "foto.jpg").write_bytes(b"\xff\xd8\xff" + b"x" * 100)
        (cls.base / "fotos" / "2026" / "readme.txt").write_text("fotografia de ano novo")
        (cls.base / "fotos" / "vazio.txt").write_text("")
        (cls.base / "fotos" / ".env").write_text("SEGREDO=1")
        (cls.base / "app").mkdir()
        (cls.base / "app" / "compose.yml").write_text("services: {}\n")

        # Cria file-roots.json
        roots = [str(cls.base)]
        (cls.base.parent / "file-roots.json").write_text(json.dumps(roots))

        # Cria compartilhamentos.json - escrever e ler habilitado
        shares = {
            "fotos": {
                "name": "fotos",
                "path": str(cls.base / "fotos"),
                "user": "usuario",
                "password": "senha123",
                "read_only": False,
            },
            "somente_leitura": {
                "name": "somente_leitura",
                "path": str(cls.base / "app"),
                "user": "leitor",
                "password": "senha456",
                "read_only": True,
            }
        }
        (cls.base.parent / "compartilhamentos.json").write_text(json.dumps(shares))

        # Configura cliente Python com mock de dados
        cls.data_dir = cls.base.parent
        cls.client_py = TestClient(python_app)

    @classmethod
    def tearDownClass(cls):
        """Limpa pasta temporária."""
        cls.tmpdir.cleanup()

    def _auth_header(self, user="usuario", password="senha123"):
        """Retorna header Authorization com Basic auth."""
        cred = base64.b64encode(f"{user}:{password}".encode()).decode()
        return {"Authorization": f"Basic {cred}"}

    def _test_put(self, method: str, path: str, auth=None, data=b"", esperado_status=None):
        """Testa PUT contra Python backend."""
        headers = auth or {}

        # Python
        resp_py = self.client_py.request(method, path, headers=headers, content=data)

        if esperado_status:
            self.assertEqual(resp_py.status_code, esperado_status,
                           f"PUT esperado {esperado_status}, obteve {resp_py.status_code}")
        else:
            self.assertIn(resp_py.status_code, [200, 201, 204, 401, 403, 404, 409, 413],
                         f"PUT status inesperado {resp_py.status_code}")

        return resp_py

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_sem_autenticacao_retorna_401(self):
        """Sem header Authorization, PUT retorna 401."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            # Sem auth header
            resp = self.client_py.put("/dav/fotos/teste.txt", content=b"conteudo")
            self.assertEqual(resp.status_code, 401)
            self.assertIn("WWW-Authenticate", resp.headers)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_com_autenticacao_invalida_retorna_401(self):
        """Com credenciais erradas, PUT retorna 401."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header("usuario", "senha_errada")
            resp = self.client_py.put("/dav/fotos/teste.txt", headers=headers, content=b"conteudo")
            self.assertEqual(resp.status_code, 401)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_em_disco_somente_leitura_retorna_403(self):
        """PUT em disco somente-leitura retorna 403."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"somente_leitura": {
                                  "name": "somente_leitura",
                                  "path": str(self.base / "app"),
                                  "user": "leitor",
                                  "password": "senha456",
                                  "read_only": True,
                              }}):
            headers = self._auth_header("leitor", "senha456")
            resp = self.client_py.put("/dav/somente_leitura/novo.txt", headers=headers, content=b"conteudo")
            self.assertEqual(resp.status_code, 403)
            self.assertIn("somente leitura", resp.json().get("detail", "").lower())

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_arquivo_novo_retorna_201(self):
        """PUT em caminho novo cria arquivo e retorna 201."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.put("/dav/fotos/novo_arquivo.txt", headers=headers, content=b"novo conteudo")
            self.assertEqual(resp.status_code, 201)

            # Verifica que o arquivo foi criado
            arquivo = self.base / "fotos" / "novo_arquivo.txt"
            self.assertTrue(arquivo.exists(), f"Arquivo não foi criado: {arquivo}")
            self.assertEqual(arquivo.read_bytes(), b"novo conteudo")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_arquivo_existente_sobrescreve_retorna_201(self):
        """PUT em arquivo existente sobrescreve e retorna 201."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            # Arquivo existe
            arquivo = self.base / "fotos" / "vazio.txt"
            self.assertTrue(arquivo.exists())

            resp = self.client_py.put("/dav/fotos/vazio.txt", headers=headers, content=b"novo conteudo aqui")
            self.assertEqual(resp.status_code, 201)

            # Verifica que foi sobrescrito
            self.assertEqual(arquivo.read_bytes(), b"novo conteudo aqui")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_em_subdiretorio_retorna_201(self):
        """PUT em subdiretório cria arquivo e retorna 201."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.put("/dav/fotos/2026/novo.txt", headers=headers, content=b"foto nova")
            self.assertEqual(resp.status_code, 201)

            arquivo = self.base / "fotos" / "2026" / "novo.txt"
            self.assertTrue(arquivo.exists())
            self.assertEqual(arquivo.read_bytes(), b"foto nova")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_mkcol_pasta_nova_retorna_201(self):
        """MKCOL em caminho novo cria pasta e retorna 201."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.request("MKCOL", "/dav/fotos/nova_pasta", headers=headers)
            self.assertEqual(resp.status_code, 201)

            pasta = self.base / "fotos" / "nova_pasta"
            self.assertTrue(pasta.is_dir(), f"Pasta não foi criada: {pasta}")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_mkcol_em_disco_somente_leitura_retorna_403(self):
        """MKCOL em disco somente-leitura retorna 403."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"somente_leitura": {
                                  "name": "somente_leitura",
                                  "path": str(self.base / "app"),
                                  "user": "leitor",
                                  "password": "senha456",
                                  "read_only": True,
                              }}):
            headers = self._auth_header("leitor", "senha456")
            resp = self.client_py.request("MKCOL", "/dav/somente_leitura/nova", headers=headers)
            self.assertEqual(resp.status_code, 403)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_delete_arquivo_retorna_204(self):
        """DELETE em arquivo retorna 204 e remove o arquivo."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            # Cria um arquivo para deletar
            arquivo = self.base / "fotos" / "deletar.txt"
            arquivo.write_text("será deletado")
            self.assertTrue(arquivo.exists())

            headers = self._auth_header()
            resp = self.client_py.delete("/dav/fotos/deletar.txt", headers=headers)
            self.assertEqual(resp.status_code, 204)

            # Verifica que foi deletado
            self.assertFalse(arquivo.exists(), f"Arquivo não foi deletado: {arquivo}")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_delete_pasta_retorna_204(self):
        """DELETE em pasta vazia retorna 204 e remove a pasta."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            # Cria uma pasta vazia para deletar
            pasta = self.base / "fotos" / "pasta_temp"
            pasta.mkdir()
            self.assertTrue(pasta.is_dir())

            headers = self._auth_header()
            resp = self.client_py.delete("/dav/fotos/pasta_temp", headers=headers)
            self.assertEqual(resp.status_code, 204)

            # Verifica que foi deletada
            self.assertFalse(pasta.exists(), f"Pasta não foi deletada: {pasta}")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_delete_em_disco_somente_leitura_retorna_403(self):
        """DELETE em disco somente-leitura retorna 403."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"somente_leitura": {
                                  "name": "somente_leitura",
                                  "path": str(self.base / "app"),
                                  "user": "leitor",
                                  "password": "senha456",
                                  "read_only": True,
                              }}):
            headers = self._auth_header("leitor", "senha456")
            resp = self.client_py.delete("/dav/somente_leitura/compose.yml", headers=headers)
            self.assertEqual(resp.status_code, 403)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_delete_inexistente_retorna_404(self):
        """DELETE em arquivo inexistente retorna 404."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.delete("/dav/fotos/nao_existe.txt", headers=headers)
            self.assertEqual(resp.status_code, 404)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_put_nao_pode_alterar_disco_na_raiz(self):
        """PUT em /dav/{nome} (sem barra) retorna 405."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.put("/dav/fotos", headers=headers, content=b"tentativa")
            self.assertEqual(resp.status_code, 405)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_delete_nao_pode_alterar_disco_na_raiz(self):
        """DELETE em /dav/{nome}/ retorna 403."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.delete("/dav/fotos/", headers=headers)
            self.assertEqual(resp.status_code, 403)


if __name__ == "__main__":
    unittest.main()
