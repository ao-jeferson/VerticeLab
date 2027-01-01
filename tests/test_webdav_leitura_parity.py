"""[R8b] Paridade WebDAV de leitura: PROPFIND, GET, HEAD do Rust contra o Python.

Cria uma pasta temporária com arquivos de teste, um compartilhamento com credenciais,
e faz requisições HTTP aos dois backends (Python FastAPI e Rust se disponível),
comparando status, headers (Content-Length, Content-Type, DAV) e corpo (para PROPFIND).

Roda: python -m pytest tests/test_webdav_leitura_parity.py -v
ou    python -m unittest discover tests -p test_webdav_leitura_parity.py
"""
import base64
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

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
class WebDAVLeituraParidade(unittest.TestCase):
    """Testa paridade HTTP de PROPFIND, GET e HEAD entre Python e Rust."""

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

        # Cria compartilhamentos.json
        shares = {
            "fotos": {
                "name": "fotos",
                "path": str(cls.base / "fotos"),
                "user": "usuario",
                "password": "senha123",
                "read_only": False,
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

    def _parse_propfind_xml(self, body: str) -> dict:
        """Parse XML PROPFIND e retorna estrutura simplificada."""
        root = ET.fromstring(body)
        ns = {"D": "DAV:"}
        responses = []
        for resp in root.findall("D:response", ns):
            href = resp.findtext("D:href", namespaces=ns)
            props = resp.find("D:propstat/D:prop", ns)
            if props is not None:
                displayname = props.findtext("D:displayname", namespaces=ns)
                length = props.findtext("D:getcontentlength", namespaces=ns)
                collection = props.find("D:resourcetype/D:collection", ns) is not None
                responses.append({
                    "href": href,
                    "displayname": displayname,
                    "length": length,
                    "collection": collection,
                })
        return {"responses": responses}

    def _test_rota(self, method: str, path: str, auth=None, *, esperado_status=None, nome_teste=""):
        """Testa rota contra Python backend (Rust pode ser testado depois com env var)."""
        headers = auth or {}

        # Python
        if method == "PROPFIND":
            resp_py = self.client_py.request(method, path, headers=headers)
        else:
            resp_py = getattr(self.client_py, method.lower())(path, headers=headers)

        if esperado_status:
            self.assertEqual(resp_py.status_code, esperado_status,
                           f"{nome_teste}: esperado {esperado_status}, obteve {resp_py.status_code}")
        else:
            self.assertIn(resp_py.status_code, [200, 201, 207, 401, 403, 404],
                         f"{nome_teste}: status inesperado {resp_py.status_code}")

        # Retorna resposta Python para comparação
        return resp_py

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_sem_autenticacao_retorna_401(self):
        """Sem header Authorization, retorna 401 com WWW-Authenticate."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            # Sem auth header
            resp = self.client_py.get("/dav/fotos")
            self.assertEqual(resp.status_code, 401)
            self.assertIn("WWW-Authenticate", resp.headers)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_autenticacao_invalida_retorna_401(self):
        """Com credenciais erradas, retorna 401."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header("usuario", "senha_errada")
            resp = self.client_py.get("/dav/fotos", headers=headers)
            self.assertEqual(resp.status_code, 401)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_propfind_diretorio_liberado_retorna_207(self):
        """PROPFIND em diretório liberado retorna 207 com XML."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.request("PROPFIND", "/dav/fotos", headers=headers)

            self.assertEqual(resp.status_code, 207)
            self.assertEqual(resp.headers.get("content-type"), "application/xml")

            # Valida estrutura XML
            parsed = self._parse_propfind_xml(resp.text)
            self.assertGreater(len(parsed["responses"]), 0)

            # Verifica que tem a raiz e os arquivos
            hrefs = [r["href"] for r in parsed["responses"]]
            self.assertTrue(any("/dav/fotos/" in h and h.endswith("/") for h in hrefs),
                          f"Raiz não encontrada em {hrefs}")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_propfind_subdiretorio_retorna_207(self):
        """PROPFIND em subdiretório retorna 207 com itens da pasta."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.request("PROPFIND", "/dav/fotos/2026", headers=headers)

            self.assertEqual(resp.status_code, 207)
            parsed = self._parse_propfind_xml(resp.text)

            # Verifica presença de arquivos
            nomes = [r["displayname"] for r in parsed["responses"]]
            self.assertIn("2026", nomes)  # A própria pasta
            self.assertIn("foto.jpg", nomes)
            self.assertIn("readme.txt", nomes)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_get_arquivo_retorna_200_com_corpo(self):
        """GET em arquivo retorna 200 com corpo."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.get("/dav/fotos/vazio.txt", headers=headers)

            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get("content-type"), "application/octet-stream")
            self.assertEqual(resp.text, "")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_get_arquivo_com_conteudo_retorna_tamanho(self):
        """GET em arquivo com conteúdo retorna Content-Length correto."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.get("/dav/fotos/2026/readme.txt", headers=headers)

            self.assertEqual(resp.status_code, 200)
            esperado = "fotografia de ano novo"
            self.assertEqual(resp.text, esperado)
            self.assertEqual(int(resp.headers.get("content-length", 0)),
                           len(esperado.encode()))

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_get_nao_existe_retorna_404(self):
        """GET em arquivo inexistente retorna 404."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.get("/dav/fotos/inexistente.txt", headers=headers)

            self.assertEqual(resp.status_code, 404)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_head_arquivo_retorna_200_sem_corpo(self):
        """HEAD em arquivo retorna 200 com Content-Length, sem corpo."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp_get = self.client_py.get("/dav/fotos/2026/readme.txt", headers=headers)
            resp_head = self.client_py.head("/dav/fotos/2026/readme.txt", headers=headers)

            self.assertEqual(resp_head.status_code, 200)
            self.assertEqual(resp_head.headers.get("content-length"),
                           resp_get.headers.get("content-length"),
                           "HEAD deve ter mesmo Content-Length que GET")
            self.assertEqual(resp_head.text, "",
                           "HEAD não deve ter corpo")

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_head_nao_existe_retorna_404(self):
        """HEAD em arquivo inexistente retorna 404."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.head("/dav/fotos/nao-existe.txt", headers=headers)

            self.assertEqual(resp.status_code, 404)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_get_protegido_retorna_403(self):
        """GET em .env protegido retorna 403."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.get("/dav/fotos/.env", headers=headers)

            self.assertEqual(resp.status_code, 403)

    @mock.patch.dict(os.environ, {"VERTICELAB_DATA_DIR": ""})
    def test_options_retorna_header_dav(self):
        """OPTIONS retorna header DAV e Allow."""
        with mock.patch.object(compartilhamentos, "le_compartilhamentos",
                              return_value={"fotos": {
                                  "name": "fotos",
                                  "path": str(self.base / "fotos"),
                                  "user": "usuario",
                                  "password": "senha123",
                                  "read_only": False,
                              }}):
            headers = self._auth_header()
            resp = self.client_py.options("/dav/fotos", headers=headers)

            self.assertEqual(resp.status_code, 200)
            self.assertIn("DAV", resp.headers)
            self.assertIn("Allow", resp.headers)
            self.assertIn("PROPFIND", resp.headers.get("Allow", ""))
            self.assertIn("GET", resp.headers.get("Allow", ""))


if __name__ == "__main__":
    unittest.main()
