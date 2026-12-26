"""Serviços de fora do VerticeLab, simulados para os testes de ponta a ponta. Nunca vai para produção.

A mesma imagem faz os quatro papéis, escolhidos pelo ambiente que o docker-compose.yml já define:
- externos (E2E_EXTERNOS): Git com HTTPS e token, Open-Meteo, ipify, ntfy, Telegram, Docker Hub e o catálogo da Loja;
- Komodo Core (KOMODO_DATABASE_ADDRESS): só as chamadas da API que o painel usa;
- Komodo Periphery (PERIPHERY_PASSKEY): roda o docker compose de verdade, com o socket do Docker;
- banco do Komodo (nenhum dos dois): só fica no ar, porque o Core simulado guarda tudo na memória.
"""

import base64
import gzip
import json
import os
import secrets
import ssl
import subprocess
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx

PERIPHERY = "http://verticelab-komodo-periphery:8120"


class Resposta(Exception):
    """Interrompe o atendimento com um código de erro."""

    def __init__(self, codigo: int, texto: str):
        super().__init__(texto)
        self.codigo = codigo


class Base(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def corpo(self) -> bytes:
        if "chunked" not in self.headers.get("Transfer-Encoding", ""):
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))
        partes = []
        while tamanho := int(self.rfile.readline().split(b";")[0], 16):
            partes.append(self.rfile.read(tamanho))
            self.rfile.readline()
        self.rfile.readline()
        return b"".join(partes)

    def responder(self, codigo: int, corpo: bytes, cabecalhos: dict | None = None) -> None:
        self.send_response(codigo)
        for nome, valor in (cabecalhos or {}).items():
            self.send_header(nome, valor)
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def json(self, valor, codigo: int = 200) -> None:
        self.responder(codigo, json.dumps(valor).encode(), {"Content-Type": "application/json"})

    def atender(self, corpo: bytes) -> None:
        raise NotImplementedError

    def tratar(self) -> None:
        corpo = self.corpo()
        try:
            self.atender(corpo)
        except Resposta as erro:
            print(f"{self.command} {self.path}: {erro.codigo} {erro}", flush=True)
            self.json({"error": str(erro)}, erro.codigo)

    do_GET = do_HEAD = do_POST = tratar

    def log_message(self, *args) -> None:
        pass


# ---------- serviços externos ----------

GIT_ROOT = Path("/git")
TOKENS = {"token-de-teste-gravacao": True, "token-de-teste-leitura": False}  # token -> pode gravar
CIDADES = [{"name": "Curitiba", "admin1": "Paraná", "country": "Brasil", "latitude": -25.43, "longitude": -49.27},
           {"name": "Recife", "admin1": "Pernambuco", "country": "Brasil", "latitude": -8.05, "longitude": -34.88}]


class Externos(Base):
    def atender(self, corpo: bytes) -> None:
        host = self.headers.get("Host", "").split(":")[0]
        url = urlsplit(self.path)
        busca = parse_qs(url.query)
        if host == "git.e2e.test":
            self.git(url, corpo)
        elif host == "geocoding-api.open-meteo.com":
            nome = busca["name"][0].lower()
            self.json({"results": [c for c in CIDADES if nome in c["name"].lower()]})
        elif host == "api.open-meteo.com":
            self.json(previsao(float(busca["latitude"][0])))
        elif host == "api.ipify.org":
            self.responder(200, b"203.0.113.10")  # faixa reservada para documentação
        elif host == "ntfy.e2e.test":
            self.aviso("ntfy", json.loads(corpo)["message"])
        elif host == "registry-1.docker.io":
            # O registro de verdade que roda no servidor: é nele que o teste publica a versão nova do app.
            r = httpx.request(self.command, f"http://e2e-registro:5000{self.path}", headers={"Accept": self.headers.get("Accept", "*/*")})
            self.responder(r.status_code, r.content, {n: r.headers[n] for n in ("Content-Type", "Docker-Content-Digest", "Link") if n in r.headers})
        elif host == "api.telegram.org":
            if url.path != "/botbot-de-teste/sendMessage":
                raise Resposta(401, "bot desconhecido")
            self.aviso("telegram", json.loads(corpo)["text"])
        else:
            # Catálogo da Loja fora do ar: o painel usa a cópia que vem com ele, e o teste não muda com o site.
            raise Resposta(404, "não existe")

    def aviso(self, canal: str, texto: str) -> None:
        # Os testes leem as mensagens recebidas no log deste container.
        print(f"[{canal}] {texto}", flush=True)
        self.json({"ok": True})

    def git(self, url, corpo: bytes) -> None:
        usuario, _, senha = base64.b64decode(self.headers.get("Authorization", "").removeprefix("Basic ")).decode().partition(":")
        if usuario != "x-access-token" or senha not in TOKENS:
            self.responder(401, b"", {"WWW-Authenticate": 'Basic realm="git"'})
            return
        if "git-receive-pack" in self.path and not TOKENS[senha]:
            raise Resposta(403, "token sem escrita")
        if self.headers.get("Content-Encoding") == "gzip":
            corpo = gzip.decompress(corpo)
        ambiente = {
            "PATH": os.environ["PATH"], "GIT_PROJECT_ROOT": str(GIT_ROOT), "GIT_HTTP_EXPORT_ALL": "1", "REMOTE_USER": usuario,
            "REQUEST_METHOD": self.command, "PATH_INFO": url.path, "QUERY_STRING": url.query,
            "CONTENT_TYPE": self.headers.get("Content-Type", ""), "CONTENT_LENGTH": str(len(corpo)),
            "GIT_PROTOCOL": self.headers.get("Git-Protocol", ""),
        }
        saida = subprocess.run(["git", "http-backend"], input=corpo, env=ambiente, capture_output=True).stdout
        topo, _, resto = saida.partition(b"\r\n\r\n")
        cabecalhos = dict(linha.split(": ", 1) for linha in topo.decode().split("\r\n"))
        self.responder(int(cabecalhos.pop("Status", "200").split()[0]), resto, cabecalhos)


def previsao(latitude: float) -> dict:
    """Números fixos, e um por cidade: o teste confere que a troca de cidade chegou à tela."""
    dias = [str(date.today() + timedelta(days=n)) for n in range(4)]
    return {
        "current": {"temperature_2m": 18 if latitude < -20 else 29, "apparent_temperature": 17, "relative_humidity_2m": 72,
                    "wind_speed_10m": 11, "weather_code": 61, "is_day": 1},
        "daily": {"time": dias, "weather_code": [61, 3, 0, 95], "temperature_2m_max": [21, 23, 25, 20],
                  "temperature_2m_min": [12, 13, 14, 11], "precipitation_probability_max": [80, 20, 0, 90]},
    }


def externos() -> None:
    repositorio = GIT_ROOT / "apps.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(repositorio)], check=True)
    subprocess.run(["git", "-C", str(repositorio), "config", "http.receivepack", "true"], check=True)
    servidor = ThreadingHTTPServer(("", 443), Externos)
    contexto = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    contexto.load_cert_chain("/usr/local/share/ca-certificates/e2e.crt", "/etc/ssl/e2e.key")
    servidor.socket = contexto.wrap_socket(servidor.socket, server_side=True)
    servidor.serve_forever()


# ---------- Komodo Core ----------

def novo_id() -> str:
    return secrets.token_hex(12)


class Komodo(Base):
    trava = threading.RLock()
    senha = os.getenv("KOMODO_INIT_ADMIN_PASSWORD", "")
    usuario = os.getenv("KOMODO_INIT_ADMIN_USERNAME", "admin")
    sessoes: set[str] = set()
    chaves: dict[str, str] = {}
    servidores: dict[str, dict] = {}
    stacks: dict[str, dict] = {}
    updates: dict[str, dict] = {}

    def atender(self, corpo: bytes) -> None:
        # O cliente usa as duas formas da API: /read/Tipo com os parâmetros, e /read com {type, params}.
        partes = urlsplit(self.path).path.strip("/").split("/")
        dados = json.loads(corpo or b"{}")
        area, tipo, dados = (*partes, dados) if len(partes) == 2 else (partes[0], dados.get("type", ""), dados.get("params") or {})
        if tipo != "LoginLocalUser" and not self.autenticado():
            raise Resposta(401, "sem acesso")
        acao = getattr(self, f"{area}_{tipo}", None)
        if acao is None:
            raise Resposta(400, f"o Komodo simulado não conhece {area}/{tipo}")
        with self.trava:
            self.json(acao(dados))

    def autenticado(self) -> bool:
        chave = self.headers.get("X-API-KEY", "")
        return self.headers.get("Authorization") in self.sessoes or bool(chave) and self.chaves.get(chave) == self.headers.get("X-API-SECRET")

    def auth_LoginLocalUser(self, d):
        if (d.get("username"), d.get("password")) != (self.usuario, Komodo.senha):
            raise Resposta(401, "usuário ou senha inválidos")
        jwt = secrets.token_urlsafe(24)
        self.sessoes.add(jwt)
        return {"jwt": jwt}

    def auth_GetUser(self, d):
        return {"username": self.usuario}

    def user_CreateApiKey(self, d):
        chave, segredo = f"K-{novo_id()}", f"S-{novo_id()}"
        self.chaves[chave] = segredo
        return {"key": chave, "secret": segredo}

    def write_UpdateUserPassword(self, d):
        Komodo.senha = d["password"]
        return {}

    def read_GetVersion(self, d):
        return {"version": "e2e"}

    def read_ListServers(self, d):
        return [{"id": i, "name": s["name"], "info": {"address": s["config"]["address"]}} for i, s in self.servidores.items()]

    def write_CreateServer(self, d):
        novo = novo_id()
        self.servidores[novo] = d
        return {"_id": {"$oid": novo}}

    def read_GetServerState(self, d):
        return {"status": "Ok" if periphery("GET", "/estado").is_success else "NotOk"}

    def stack(self, ref: str) -> str:
        achado = next((i for i, s in self.stacks.items() if ref in (i, s["name"])), None)
        if achado is None:
            raise Resposta(500, f"não há Stack {ref}")
        return achado

    def read_ListStacks(self, d):
        return [{"id": i, "name": s["name"], "info": {"state": "running"}} for i, s in self.stacks.items()]

    def read_GetStack(self, d):
        return self.stacks[self.stack(d["stack"])]

    def write_CreateStack(self, d):
        self.stacks[novo_id()] = {"name": d["name"], "config": dict(d["config"])}
        return {}

    def write_UpdateStack(self, d):
        self.stacks[self.stack(d["id"])]["config"].update(d["config"])
        return {}

    def write_DeleteStack(self, d):
        del self.stacks[self.stack(d["id"])]
        return {}

    def execute_DeployStack(self, d):
        return self.executar(d["stack"], "deploy")

    def execute_DestroyStack(self, d):
        return self.executar(d["stack"], "destroy")

    def executar(self, ref: str, acao: str) -> dict:
        alvo, novo = self.stack(ref), novo_id()
        stack = json.loads(json.dumps(self.stacks[alvo]))
        self.updates[novo] = {"_id": {"$oid": novo}, "status": "InProgress", "success": False, "logs": [], "target": {"type": "Stack", "id": alvo}}
        threading.Thread(target=self.rodar, args=(novo, acao, stack), daemon=True).start()
        return self.updates[novo]

    @classmethod
    def rodar(cls, update: str, acao: str, stack: dict) -> None:
        try:
            log = periphery("POST", f"/{acao}", stack).json()
        except (httpx.HTTPError, ValueError) as erro:
            log = {"stage": acao, "success": False, "stdout": "", "stderr": f"periphery: {erro}"}
        with cls.trava:
            cls.updates[update] = {**cls.updates[update], "logs": [log], "success": log["success"], "status": "Complete"}

    def read_GetUpdate(self, d):
        return self.updates[d["id"]]


def periphery(metodo: str, caminho: str, dados: dict | None = None) -> httpx.Response:
    return httpx.request(metodo, PERIPHERY + caminho, json=dados, headers={"X-Passkey": os.environ["KOMODO_PASSKEY"]}, timeout=600)


# ---------- Komodo Periphery ----------

class Periphery(Base):
    def atender(self, corpo: bytes) -> None:
        if self.headers.get("X-Passkey") != os.environ["PERIPHERY_PASSKEY"]:
            raise Resposta(401, "passkey errada")
        if self.path == "/estado":
            self.json({})
            return
        stack = json.loads(corpo)
        nome, config = stack["name"], stack["config"]
        pasta = Path(os.environ["PERIPHERY_ROOT_DIRECTORY"]) / "stacks" / nome
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "compose.yaml").write_text(config["file_contents"], encoding="utf-8")
        (pasta / ".env").write_text(config.get("environment", ""), encoding="utf-8")
        comando = {"/deploy": ["up", "-d"], "/destroy": ["down"]}[self.path]
        r = subprocess.run(["docker", "compose", "-p", nome, "-f", "compose.yaml", "--env-file", ".env", *comando],
                           cwd=pasta, capture_output=True, text=True)
        self.json({"stage": "compose " + comando[0], "success": r.returncode == 0, "stdout": r.stdout, "stderr": r.stderr})


if __name__ == "__main__":
    if os.getenv("E2E_EXTERNOS"):
        externos()
    elif os.getenv("KOMODO_DATABASE_ADDRESS"):
        ThreadingHTTPServer(("", 9120), Komodo).serve_forever()
    elif os.getenv("PERIPHERY_PASSKEY"):
        ThreadingHTTPServer(("", 8120), Periphery).serve_forever()
    else:
        threading.Event().wait()
