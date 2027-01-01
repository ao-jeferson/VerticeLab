"""[R8b] Teste de integração WebDAV Rust: valida PROPFIND, GET, HEAD contra comportamento esperado.

Este teste não depende do backend Python. Ele:
1. Cria uma estrutura de arquivos de teste
2. Escreve configuração de compartilhamentos
3. Faz requisições HTTP diretas aos endpoints /dav
4. Valida status, headers e corpo de resposta

Roda: VERTICELAB_DAV_INTEGRACAO_URL=http://127.0.0.1:8100 python3 -m unittest tests.test_webdav_rust_integration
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
import http.client
import urllib.request
import urllib.error

RAIZ = Path(__file__).resolve().parent.parent


@unittest.skipUnless(
    os.environ.get("VERTICELAB_DAV_INTEGRACAO_URL"),
    "Requer servidor Rust rodando: aponte VERTICELAB_DAV_INTEGRACAO_URL (ex.: http://127.0.0.1:8100)",
)
class WebDAVRustIntegration(unittest.TestCase):
    """Testa integração do WebDAV Rust: PROPFIND, GET, HEAD com autenticação."""

    @classmethod
    def setUpClass(cls):
        """Cria estrutura de teste: arquivos, compartilhamentos, configuração."""
        cls.tmpdir = tempfile.TemporaryDirectory()
        cls.base = Path(cls.tmpdir.name)

        # Estrutura de arquivos de teste
        (cls.base / "fotos").mkdir()
        (cls.base / "fotos" / "2026").mkdir()
        (cls.base / "fotos" / "2026" / "foto.jpg").write_bytes(b"\xff\xd8\xff" + b"x" * 100)
        (cls.base / "fotos" / "2026" / "readme.txt").write_text("fotografia de ano novo")
        (cls.base / "fotos" / "vazio.txt").write_text("")
        (cls.base / "fotos" / ".env").write_text("SEGREDO=1")
        (cls.base / "app").mkdir()
        (cls.base / "app" / "compose.yml").write_text("services: {}\n")

        # Configuração de raizes
        roots = [str(cls.base)]
        (cls.base.parent / "file-roots.json").write_text(json.dumps(roots))

        # Configuração de compartilhamentos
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

        # Configura variáveis de ambiente
        cls.data_dir = str(cls.base.parent)
        os.environ["VERTICELAB_DATA_DIR"] = cls.data_dir

        # URL base do servidor Rust de teste, vinda do ambiente.
        cls.base_url = os.environ["VERTICELAB_DAV_INTEGRACAO_URL"].rstrip("/")
        cls.share_name = "fotos"

    @classmethod
    def tearDownClass(cls):
        """Limpa ambiente de teste."""
        cls.tmpdir.cleanup()
        if "VERTICELAB_DATA_DIR" in os.environ:
            del os.environ["VERTICELAB_DATA_DIR"]

    def _auth_header(self, user="usuario", password="senha123"):
        """Retorna header Authorization com Basic auth."""
        cred = base64.b64encode(f"{user}:{password}".encode()).decode()
        return {"Authorization": f"Basic {cred}"}

    def _http_request(self, method, path, auth=None, **kwargs):
        """Faz requisição HTTP e retorna (status, headers, body)."""
        headers = auth.copy() if auth else {}
        url = f"{self.base_url}{path}"

        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, dict(resp.headers), resp.read().decode('utf-8', errors='ignore')
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode('utf-8', errors='ignore')

    def _parse_propfind_xml(self, body):
        """Parse XML PROPFIND."""
        try:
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
            return {"responses": responses, "valid_xml": True}
        except Exception as e:
            return {"responses": [], "valid_xml": False, "error": str(e)}

    def test_sem_autenticacao_retorna_401(self):
        """PROPFIND sem header Authorization retorna 401."""
        path = f"/dav/{self.share_name}"
        status, headers, body = self._http_request("PROPFIND", path)
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")
        self.assertIn("WWW-Authenticate", headers, "Deve ter WWW-Authenticate header")

    def test_autenticacao_invalida_retorna_401(self):
        """GET com credenciais erradas retorna 401."""
        path = f"/dav/{self.share_name}"
        auth = self._auth_header("usuario", "senha_errada")
        status, headers, body = self._http_request("GET", path, auth=auth)
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")

    def test_options_retorna_dav_header(self):
        """OPTIONS retorna header DAV e Allow."""
        path = f"/dav/{self.share_name}"
        auth = self._auth_header()
        status, headers, body = self._http_request("OPTIONS", path, auth=auth)
        self.assertEqual(status, 200, f"Esperado 200, obteve {status}")
        self.assertIn("DAV", headers, "Deve ter header DAV")
        self.assertIn("Allow", headers, "Deve ter header Allow")
        self.assertIn("PROPFIND", headers.get("Allow", ""), "Allow deve incluir PROPFIND")

    def test_propfind_diretorio_retorna_207_com_xml(self):
        """PROPFIND em diretório liberado retorna 207 com XML."""
        path = f"/dav/{self.share_name}"
        auth = self._auth_header()
        status, headers, body = self._http_request("PROPFIND", path, auth=auth)

        self.assertEqual(status, 207, f"Esperado 207, obteve {status}")
        self.assertEqual(headers.get("content-type", ""), "application/xml",
                        "Content-Type deve ser application/xml")

        # Valida XML
        parsed = self._parse_propfind_xml(body)
        self.assertTrue(parsed["valid_xml"], f"XML inválido: {parsed.get('error')}")
        self.assertGreater(len(parsed["responses"]), 0, "Deve ter responses no PROPFIND")

    def test_propfind_subdiretorio_retorna_itens(self):
        """PROPFIND em subdiretório retorna itens da pasta."""
        path = f"/dav/{self.share_name}/2026"
        auth = self._auth_header()
        status, headers, body = self._http_request("PROPFIND", path, auth=auth)

        self.assertEqual(status, 207)
        parsed = self._parse_propfind_xml(body)
        self.assertTrue(parsed["valid_xml"])

        # Verifica presença de arquivos
        nomes = [r.get("displayname") for r in parsed["responses"] if r.get("displayname")]
        self.assertIn("2026", nomes, f"Pasta 2026 não encontrada em {nomes}")
        self.assertIn("foto.jpg", nomes, f"Arquivo foto.jpg não encontrado em {nomes}")

    def test_get_arquivo_retorna_conteudo(self):
        """GET em arquivo retorna 200 com conteúdo."""
        path = f"/dav/{self.share_name}/vazio.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("GET", path, auth=auth)

        self.assertEqual(status, 200)
        self.assertEqual(body, "", "Arquivo vazio.txt deve estar vazio")

    def test_get_arquivo_com_tamanho(self):
        """GET em arquivo retorna Content-Length correto."""
        path = f"/dav/{self.share_name}/2026/readme.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("GET", path, auth=auth)

        self.assertEqual(status, 200)
        esperado = "fotografia de ano novo"
        self.assertEqual(body, esperado)

        content_length = headers.get("content-length", "0")
        self.assertEqual(int(content_length), len(esperado.encode()),
                        f"Content-Length {content_length} não bate com tamanho {len(esperado.encode())}")

    def test_get_nao_existe_retorna_404(self):
        """GET em arquivo inexistente retorna 404."""
        path = f"/dav/{self.share_name}/inexistente.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("GET", path, auth=auth)
        self.assertEqual(status, 404)

    def test_head_retorna_headers_sem_corpo(self):
        """HEAD retorna 200 com Content-Length, sem corpo."""
        path = f"/dav/{self.share_name}/2026/readme.txt"
        auth = self._auth_header()

        # Compara GET vs HEAD
        status_get, headers_get, body_get = self._http_request("GET", path, auth=auth)
        status_head, headers_head, body_head = self._http_request("HEAD", path, auth=auth)

        self.assertEqual(status_head, 200)
        self.assertEqual(headers_head.get("content-length"), headers_get.get("content-length"),
                        "HEAD deve ter mesmo Content-Length que GET")
        self.assertEqual(body_head, "", "HEAD não deve ter corpo")

    def test_head_nao_existe_retorna_404(self):
        """HEAD em arquivo inexistente retorna 404."""
        path = f"/dav/{self.share_name}/nao-existe.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("HEAD", path, auth=auth)
        self.assertEqual(status, 404)

    def test_get_arquivo_protegido_retorna_403(self):
        """GET em .env (arquivo protegido) retorna 403."""
        path = f"/dav/{self.share_name}/.env"
        auth = self._auth_header()
        status, headers, body = self._http_request("GET", path, auth=auth)
        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")

    @unittest.skip("Requer servidor Rust rodando")
    def test_servidor_nao_disponivel(self):
        """Placeholder para aviso se servidor não está rodando."""
        pass


if __name__ == "__main__":
    # Aviso: este teste requer o servidor Rust rodando na URL de VERTICELAB_DAV_INTEGRACAO_URL
    # Para rodar: cd backend-rs && cargo run --bin verticelab --release
    print(__doc__)
    unittest.main()
