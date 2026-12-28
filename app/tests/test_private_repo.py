"""python -m unittest discover -s tests (dentro de app/).

Repositório privado de verdade: um servidor git HTTP local (git http-backend) que só aceita o token certo.
Assim o teste usa o mesmo caminho do painel: ls-remote, consulta de gravação e clone com token.
"""

import base64
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import infra_apply

TOKEN = "token-de-teste-privado"
BRANCH = "main"


def _git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)


class PrivateGitServer:
    """Servidor HTTP que exige Basic x-access-token:TOKEN, como o GitHub com um repositório privado."""

    def __init__(self, root: Path):
        self.root = root
        expected = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
        self.expected = f"Basic {expected}"
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _serve(self):
                if self.headers.get("Authorization") != server.expected:
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", 'Basic realm="git"')
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                path, _, query = self.path.partition("?")
                env = {
                    **os.environ,
                    "GIT_PROJECT_ROOT": str(server.root),
                    "GIT_HTTP_EXPORT_ALL": "1",
                    "PATH_INFO": path,
                    "REQUEST_METHOD": self.command,
                    "QUERY_STRING": query,
                    "CONTENT_TYPE": self.headers.get("Content-Type", ""),
                    "CONTENT_LENGTH": str(len(body)),
                    "REMOTE_USER": "x-access-token",
                    "REMOTE_ADDR": "127.0.0.1",
                    "GIT_HTTP_MAX_REQUEST_BUFFER": "10M",
                }
                proc = subprocess.run(["git", "http-backend"], input=body, env=env, capture_output=True)
                head, _, payload = proc.stdout.partition(b"\r\n\r\n")
                status = 200
                headers = []
                for line in head.decode("latin-1").splitlines():
                    name, _, value = line.partition(":")
                    if name.lower() == "status":
                        status = int(value.strip().split()[0])
                    elif value:
                        headers.append((name.strip(), value.strip()))
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = _serve
            do_POST = _serve

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/gitops.git"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class PrivateRepoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vl-git-"))
        bare = cls.tmp / "gitops.git"
        _git("init", "-q", "--bare", "-b", BRANCH, str(bare))
        _git("config", "http.receivepack", "true", cwd=bare)
        work = cls.tmp / "work"
        _git("init", "-q", "-b", BRANCH, str(work))
        _git("config", "user.email", "teste@exemplo.invalid", cwd=work)
        _git("config", "user.name", "Teste", cwd=work)
        (work / "apps").mkdir()
        (work / "apps" / "exemplo" / "docker-compose.yml").parent.mkdir(parents=True)
        (work / "apps" / "exemplo" / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
        _git("add", "-A", cwd=work)
        _git("commit", "-q", "-m", "inicial", cwd=work)
        _git("remote", "add", "origin", str(bare), cwd=work)
        _git("push", "-q", "origin", BRANCH, cwd=work)
        cls.server = PrivateGitServer(cls.tmp)
        cls.server.start()
        cls.url = cls.server.url

    @classmethod
    def tearDownClass(cls):
        cls.server.stop()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_without_token_private_repo_is_reported_not_read(self):
        message = infra_apply.check_repo(self.url, BRANCH, "")
        self.assertIn("privado", message)

    def test_with_token_the_repo_is_read(self):
        message = infra_apply.check_repo(self.url, BRANCH, TOKEN)
        self.assertEqual(message, "")

    def test_wrong_token_is_refused(self):
        with self.assertRaises(ValueError):
            infra_apply.check_repo(self.url, BRANCH, "token-errado-de-teste")

    def test_token_can_write_to_private_repo(self):
        self.assertTrue(infra_apply.can_push(self.url, TOKEN))

    def test_wrong_token_cannot_write(self):
        self.assertFalse(infra_apply.can_push(self.url, "token-errado-de-teste"))

    def test_clone_with_token_from_the_panel_url_works(self):
        # Mesmo formato que main._auth_repo_url gera: o token vai no usuário da URL https.
        auth_url = self.url.replace("http://", f"http://x-access-token:{TOKEN}@", 1)
        dest = self.tmp / "clone"
        shutil.rmtree(dest, ignore_errors=True)
        _git("clone", "-q", auth_url, str(dest))
        self.assertTrue((dest / "apps" / "exemplo" / "docker-compose.yml").exists())


if __name__ == "__main__":
    unittest.main()
