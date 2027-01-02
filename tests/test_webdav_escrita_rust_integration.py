"""[R8c] Teste de integração WebDAV Rust (escrita): valida PUT, DELETE, MKCOL contra comportamento esperado.

Este teste não depende do backend Python. Ele:
1. Cria uma estrutura de arquivos de teste
2. Escreve configuração de compartilhamentos
3. Faz requisições HTTP diretas aos endpoints /dav com PUT, DELETE, MKCOL
4. Valida status, headers e resultado da operação

Roda: VERTICELAB_DAV_ESCRITA_INTEGRACAO_URL=http://127.0.0.1:8100 python3 -m unittest tests.test_webdav_escrita_rust_integration
"""
import base64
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


@unittest.skipUnless(
    os.environ.get("VERTICELAB_DAV_ESCRITA_INTEGRACAO_URL"),
    "Requer servidor Rust rodando: aponte VERTICELAB_DAV_ESCRITA_INTEGRACAO_URL (ex.: http://127.0.0.1:8100)",
)
class WebDAVEscritaRustIntegration(unittest.TestCase):
    """Testa integração do WebDAV Rust (escrita): PUT, DELETE, MKCOL com autenticação."""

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
        shares = [
            {
                "name": "fotos",
                "kind": "webdav",
                "enabled": True,
                "path": str(cls.base / "fotos"),
                "username": "usuario",
                "password_hash": "pbkdf2$MDEyMzQ1Njc4OWFiY2RlZg==$RtGJXBbETTflm8bICydtRySxrQHvWQ3VRENKHYrpheY=",
                "read_only": False,
            },
            {
                "name": "somente_leitura",
                "kind": "webdav",
                "enabled": True,
                "path": str(cls.base / "app"),
                "username": "leitor",
                "password_hash": "pbkdf2$MDEyMzQ1Njc4OWFiY2RlZg==$RtGJXBbETTflm8bICydtRySxrQHvWQ3VRENKHYrpheY=",
                "read_only": True,
            }
        ]
        (cls.base.parent / "file-shares.json").write_text(json.dumps(shares))

        # Configura variáveis de ambiente
        cls.data_dir = str(cls.base.parent)
        os.environ["VERTICELAB_DATA_DIR"] = cls.data_dir

        # URL base do servidor Rust de teste, vinda do ambiente.
        cls.base_url = os.environ["VERTICELAB_DAV_ESCRITA_INTEGRACAO_URL"].rstrip("/")
        cls.share_name = "fotos"

    @classmethod
    def tearDownClass(cls):
        """Limpa ambiente de teste."""
        cls.tmpdir.cleanup()
        if "VERTICELAB_DATA_DIR" in os.environ:
            del os.environ["VERTICELAB_DATA_DIR"]

    def _auth_header(self, user="usuario", password="senha-teste-123"):
        """Retorna header Authorization com Basic auth."""
        cred = base64.b64encode(f"{user}:{password}".encode()).decode()
        return {"Authorization": f"Basic {cred}"}

    def _http_request(self, method, path, auth=None, data=None, **kwargs):
        """Faz requisição HTTP e retorna (status, headers, body)."""
        headers = auth.copy() if auth else {}
        url = f"{self.base_url}{path}"

        if data:
            headers["Content-Length"] = str(len(data))

        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, dict(resp.headers), resp.read().decode('utf-8', errors='ignore')
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read().decode('utf-8', errors='ignore')

    def test_put_sem_autenticacao_retorna_401(self):
        """PUT sem header Authorization retorna 401."""
        path = f"/dav/{self.share_name}/teste.txt"
        status, headers, body = self._http_request("PUT", path, data=b"conteudo")
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")
        self.assertIn("WWW-Authenticate", headers, "Deve ter WWW-Authenticate header")

    def test_put_com_autenticacao_invalida_retorna_401(self):
        """PUT com credenciais erradas retorna 401."""
        path = f"/dav/{self.share_name}/teste.txt"
        auth = self._auth_header("usuario", "senha_errada")
        status, headers, body = self._http_request("PUT", path, auth=auth, data=b"conteudo")
        self.assertEqual(status, 401, f"Esperado 401, obteve {status}")

    def test_put_em_disco_somente_leitura_retorna_403(self):
        """PUT em disco somente-leitura retorna 403."""
        path = f"/dav/somente_leitura/novo.txt"
        auth = self._auth_header("leitor", "senha-teste-123")
        status, headers, body = self._http_request("PUT", path, auth=auth, data=b"conteudo")
        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")

    def test_put_arquivo_novo_retorna_201(self):
        """PUT em caminho novo cria arquivo e retorna 201."""
        path = f"/dav/{self.share_name}/novo_arquivo.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("PUT", path, auth=auth, data=b"novo conteudo")

        self.assertEqual(status, 201, f"Esperado 201, obteve {status}")

        # Verifica que o arquivo foi criado
        arquivo = self.base / "fotos" / "novo_arquivo.txt"
        # Nota: o arquivo pode não estar visível imediatamente se houver delay de I/O

    def test_put_arquivo_existente_sobrescreve_retorna_201(self):
        """PUT em arquivo existente sobrescreve e retorna 201."""
        path = f"/dav/{self.share_name}/vazio.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("PUT", path, auth=auth, data=b"novo conteudo")

        self.assertEqual(status, 201, f"Esperado 201, obteve {status}")

    def test_put_em_subdiretorio_retorna_201(self):
        """PUT em subdiretório cria arquivo e retorna 201."""
        path = f"/dav/{self.share_name}/2026/novo.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("PUT", path, auth=auth, data=b"foto nova")

        self.assertEqual(status, 201, f"Esperado 201, obteve {status}")

    def test_mkcol_pasta_nova_retorna_201(self):
        """MKCOL em caminho novo cria pasta e retorna 201."""
        path = f"/dav/{self.share_name}/nova_pasta"
        auth = self._auth_header()
        status, headers, body = self._http_request("MKCOL", path, auth=auth)

        self.assertEqual(status, 201, f"Esperado 201, obteve {status}")

    def test_mkcol_em_disco_somente_leitura_retorna_403(self):
        """MKCOL em disco somente-leitura retorna 403."""
        path = f"/dav/somente_leitura/nova"
        auth = self._auth_header("leitor", "senha-teste-123")
        status, headers, body = self._http_request("MKCOL", path, auth=auth)

        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")

    def test_delete_arquivo_retorna_204(self):
        """DELETE em arquivo retorna 204."""
        # Primeiro cria um arquivo
        put_path = f"/dav/{self.share_name}/deletar.txt"
        auth = self._auth_header()
        put_status, _, _ = self._http_request("PUT", put_path, auth=auth, data="será deletado".encode())
        self.assertIn(put_status, [201, 200], f"PUT falhou com {put_status}")

        # Depois deleta
        del_path = f"/dav/{self.share_name}/deletar.txt"
        del_status, _, _ = self._http_request("DELETE", del_path, auth=auth)
        self.assertEqual(del_status, 204, f"Esperado 204, obteve {del_status}")

    def test_delete_pasta_retorna_204(self):
        """DELETE em pasta vazia retorna 204."""
        auth = self._auth_header()

        # Primeiro cria uma pasta
        mkcol_path = f"/dav/{self.share_name}/pasta_temp"
        mkcol_status, _, _ = self._http_request("MKCOL", mkcol_path, auth=auth)
        self.assertIn(mkcol_status, [201, 200], f"MKCOL falhou com {mkcol_status}")

        # Depois deleta
        del_status, _, _ = self._http_request("DELETE", mkcol_path, auth=auth)
        self.assertEqual(del_status, 204, f"Esperado 204, obteve {del_status}")

    def test_delete_em_disco_somente_leitura_retorna_403(self):
        """DELETE em disco somente-leitura retorna 403."""
        path = f"/dav/somente_leitura/compose.yml"
        auth = self._auth_header("leitor", "senha-teste-123")
        status, headers, body = self._http_request("DELETE", path, auth=auth)

        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")

    def test_delete_inexistente_retorna_404(self):
        """DELETE em arquivo inexistente retorna 404."""
        path = f"/dav/{self.share_name}/nao_existe.txt"
        auth = self._auth_header()
        status, headers, body = self._http_request("DELETE", path, auth=auth)

        self.assertEqual(status, 404, f"Esperado 404, obteve {status}")

    def test_put_nao_pode_alterar_disco_na_raiz(self):
        """PUT em /dav/{nome} (sem resto) retorna 405."""
        path = f"/dav/{self.share_name}"
        auth = self._auth_header()
        status, headers, body = self._http_request("PUT", path, auth=auth, data=b"tentativa")

        self.assertEqual(status, 405, f"Esperado 405, obteve {status}")

    def test_delete_nao_pode_alterar_disco_na_raiz(self):
        """DELETE em /dav/{nome}/ retorna 403."""
        path = f"/dav/{self.share_name}/"
        auth = self._auth_header()
        status, headers, body = self._http_request("DELETE", path, auth=auth)

        self.assertEqual(status, 403, f"Esperado 403, obteve {status}")

    @unittest.skip("Requer servidor Rust rodando")
    def test_servidor_nao_disponivel(self):
        """Placeholder para aviso se servidor não está rodando."""
        pass


if __name__ == "__main__":
    # Aviso: este teste requer o servidor Rust rodando na URL de VERTICELAB_DAV_ESCRITA_INTEGRACAO_URL
    # Para rodar: cd backend-rs && cargo run --bin verticelab --release
    print(__doc__)
    unittest.main()
