"""Gera tests/fixtures/host_orfas_casos.json com a lógica real de host_admin.orphan_stacks.

Um Docker falso entra no lugar do módulo docker, então nada toca um servidor real.
Uso: python3 -I scripts/gera-fixture-orfas.py
"""
import json
import os
import sys
import types

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "app"))


import docker  # noqa: E402  (pacote real; só o acesso ao Docker é trocado)


class ErroDocker(docker.errors.DockerException):
    pass


ESTADO = {"containers": [], "erro": False}


class Container:
    def __init__(self, nome, labels):
        self.name = nome
        self.labels = labels


class FakeDocker:
    def from_env(self, **_):
        if ESTADO["erro"]:
            raise ErroDocker("Docker indisponível (falso)")
        client = types.SimpleNamespace()
        client.containers = types.SimpleNamespace(list=lambda all=True: list(ESTADO["containers"]))
        return client


docker.from_env = FakeDocker().from_env

import host_admin  # noqa: E402

CASOS = [
    {
        "nome": "pastas de apps, plataforma e órfãs",
        "containers": [
            {"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}},
            {"Names": ["/db-1"], "Labels": {"com.docker.compose.project": "banco"}},
            {"Names": ["/kopia"], "Labels": {}},
        ],
        "pastas": ["banco", "blog", "kopia", "antiga", "Maiuscula", "-travessao", "komodo", "velha-2", "web"],
        "erro": False,
    },
    {
        "nome": "Docker indisponível: nada é órfão",
        "containers": [],
        "pastas": ["antiga", "velha"],
        "erro": True,
    },
    {
        "nome": "sem pastas",
        "containers": [{"Names": ["/x"], "Labels": {}}],
        "pastas": [],
        "erro": False,
    },
]


def roda(caso):
    ESTADO["containers"] = [Container(c["Names"][0].lstrip("/"), c["Labels"]) for c in caso["containers"]]
    ESTADO["erro"] = caso["erro"]
    return host_admin.orphan_stacks(caso["pastas"])


saida = []
for caso in CASOS:
    resultado = roda(caso)
    saida.append({**caso, "saida": resultado})

destino = os.path.join(RAIZ, "tests", "fixtures", "host_orfas_casos.json")
with open(destino, "w", encoding="utf-8") as f:
    json.dump({"casos": saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino}")


# --- Ajuste do host (tuning): usa a mesma função real, com a saída do script trocada ---

TUNING_CASOS = [
    {
        "nome": "várias sugestões e órfã",
        "saida": "journal=250000000\napt_cache=120000000\nautoremove=3\ntmp_old=2\nstacks=blog banco antiga \nfailed=1\n",
        "containers": [
            {"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}},
            {"Names": ["/db-1"], "Labels": {"com.docker.compose.project": "banco"}},
        ],
        "erro": False,
    },
    {
        "nome": "tudo abaixo do limite",
        "saida": "journal=100\napt_cache=0\nautoremove=0\ntmp_old=0\nstacks=blog\nfailed=0\n",
        "containers": [{"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}}],
        "erro": False,
    },
    {
        "nome": "Docker indisponível: pasta não vira órfã",
        "saida": "journal=\napt_cache=\nautoremove=0\ntmp_old=0\nstacks=antiga\nfailed=0\n",
        "containers": [],
        "erro": True,
    },
]


def roda_tuning(caso):
    ESTADO["containers"] = [Container(c["Names"][0].lstrip("/"), c["Labels"]) for c in caso["containers"]]
    ESTADO["erro"] = caso["erro"]
    original = host_admin._on_host
    host_admin._on_host = lambda script, *args, **kw: caso["saida"] if script == host_admin.TUNING_SCRIPT else ""
    try:
        return host_admin.tuning()
    finally:
        host_admin._on_host = original


tuning_saida = [{**c, "itens": roda_tuning(c)} for c in TUNING_CASOS]
destino_tuning = os.path.join(RAIZ, "tests", "fixtures", "host_tuning_casos.json")
with open(destino_tuning, "w", encoding="utf-8") as f:
    json.dump({"casos": tuning_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_tuning}")


# --- Restos de apps removidos (GET /api/host/arquivos-orfaos): lógica real de host_orphans ---

import host_orphans  # noqa: E402

RESTOS = [
    {
        "nome": "dados e compose de apps instalados e removidos",
        "linhas": [
            "9000\t/srv/stacks/blog",
            "300\t/srv/stacks/antigo",
            "4000\t/srv/stacks/stacks/antigo",
            "700\t/srv/stacks/Web",
            "50\t/srv/stacks/komodo",
            "800\t/srv/stacks/Velho-App",
            "x\t/srv/stacks/ignorado",
            "10\t/outro/lugar",
        ],
        "containers": [
            {"Names": ["/web"], "Labels": {"com.docker.compose.project": "blog"}},
            {"Names": ["/WEB"], "Labels": {}},
        ],
        "erro": False,
    },
    {
        "nome": "sem nada órfão",
        "linhas": ["10\t/srv/stacks/blog"],
        "containers": [{"Names": ["/blog"], "Labels": {}}],
        "erro": False,
    },
]


def roda_restos(caso):
    ESTADO["containers"] = [Container(c["Names"][0].lstrip("/"), c["Labels"]) for c in caso["containers"]]
    ESTADO["erro"] = caso["erro"]
    original = host_orphans._lista_bruta
    host_orphans._lista_bruta = lambda: caso["linhas"]
    try:
        return host_orphans.orfaos()
    finally:
        host_orphans._lista_bruta = original


restos_saida = [{**c, "resultado": roda_restos(c)} for c in RESTOS]
destino_restos = os.path.join(RAIZ, "tests", "fixtures", "host_restos_casos.json")
with open(destino_restos, "w", encoding="utf-8") as f:
    json.dump({"casos": restos_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_restos}")


# --- Conferências (GET /api/host/conferencias): lógica real de host_checks, com o env e o find trocados ---

import host_checks  # noqa: E402

CONFERENCIAS = [
    {"nome": "tudo certo", "env": {"caminho": "/x/.env", "existe": True, "modo": "600", "ok": True, "aviso": ""}, "gravaveis": []},
    {"nome": "env legível e pasta gravável por todos", "env": {"caminho": "/x/.env", "existe": True, "modo": "644", "ok": False, "aviso": "segredos legíveis por outros usuários: deveria ser 600"}, "gravaveis": ["/srv/stacks/blog"]},
    {"nome": "env ausente", "env": {"caminho": "/x/.env", "existe": False, "ok": False, "aviso": "arquivo não encontrado"}, "gravaveis": []},
]


def roda_conferencias(caso):
    originais = (host_checks._env_info, host_checks._gravaveis_por_todos)
    host_checks._env_info = lambda: dict(caso["env"])
    host_checks._gravaveis_por_todos = lambda: list(caso["gravaveis"])
    try:
        return host_checks.conferencias()
    finally:
        host_checks._env_info, host_checks._gravaveis_por_todos = originais


conf_saida = [{**c, "resultado": roda_conferencias(c)} for c in CONFERENCIAS]
destino_conf = os.path.join(RAIZ, "tests", "fixtures", "host_conferencias_casos.json")
with open(destino_conf, "w", encoding="utf-8") as f:
    json.dump({"casos": conf_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_conf}")


# --- Certificados do Traefik (parte de certificados de GET /api/host/certificados-portas) ---
# Certificados gerados na hora, em memória. A chave privada nunca é gravada: só o PEM público vai para a fixture.

import base64 as _b64  # noqa: E402
import datetime as _dt  # noqa: E402
import tempfile as _tmp  # noqa: E402

import host_certs  # noqa: E402
from cryptography import x509 as _x509  # noqa: E402
from cryptography.hazmat.primitives import hashes as _hashes, serialization as _ser  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec as _ec  # noqa: E402
from cryptography.x509.oid import NameOID as _NameOID  # noqa: E402


def _gera_pem(nome: str, sans: list[str], fim: _dt.datetime) -> str:
    chave = _ec.generate_private_key(_ec.SECP256R1())
    nome_x = _x509.Name([_x509.NameAttribute(_NameOID.COMMON_NAME, nome)])
    cert = (
        _x509.CertificateBuilder()
        .subject_name(nome_x).issuer_name(nome_x).public_key(chave.public_key())
        .serial_number(_x509.random_serial_number())
        .not_valid_before(fim - _dt.timedelta(days=90))
        .not_valid_after(fim)
        .add_extension(_x509.SubjectAlternativeName([_x509.DNSName(s) for s in sans]), critical=False)
        .sign(chave, _hashes.SHA256())
    )
    return cert.public_bytes(_ser.Encoding.PEM).decode()


AGORA = _dt.datetime(2027, 1, 1, tzinfo=_dt.timezone.utc)
CERTS_CASOS = [
    {
        "nome": "dois certificados, um a vencer",
        "resolvedores": {
            "letsencrypt": [
                {"main": "painel.exemplo.test", "sans": ["www.exemplo.test"], "fim": _dt.datetime(2027, 3, 1, tzinfo=_dt.timezone.utc)},
                {"main": "app.exemplo.test", "sans": [], "fim": _dt.datetime(2027, 1, 20, tzinfo=_dt.timezone.utc)},
            ]
        },
    },
    {"nome": "sem arquivo", "resolvedores": None},
]


def _acme_de(caso):
    if caso["resolvedores"] is None:
        return None
    dados = {}
    for resolvedor, itens in caso["resolvedores"].items():
        certs = []
        for it in itens:
            pem = _gera_pem(it["main"], [it["main"], *it["sans"]], it["fim"])
            certs.append({"domain": {"main": it["main"], "sans": it["sans"]},
                          "certificate": _b64.b64encode(pem.encode()).decode()})
        dados[resolvedor] = {"Certificates": certs}
    return dados


certs_saida = []
for caso in CERTS_CASOS:
    acme = _acme_de(caso)
    with _tmp.TemporaryDirectory() as tmp:
        if acme is not None:
            pasta = os.path.join(tmp, "traefik", "letsencrypt")
            os.makedirs(pasta)
            with open(os.path.join(pasta, "acme.json"), "w", encoding="utf-8") as f:
                json.dump(acme, f)
        os.environ["VERTICELAB_HOST_INFRA"] = tmp
        resultado = host_certs.certificados(AGORA)
    certs_saida.append({"nome": caso["nome"], "acme": acme, "agora": AGORA.isoformat(), "resultado": resultado})
destino_certs = os.path.join(RAIZ, "tests", "fixtures", "host_certificados_casos.json")
with open(destino_certs, "w", encoding="utf-8") as f:
    json.dump({"casos": certs_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_certs}")


# --- Portas e donos (GET /api/host/certificados-portas): lógica real de host_net e host_certs ---

import host_net  # noqa: E402

PROC_TCP = [
    "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode",
    "   0: 00000000:0016 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 1001 1 0000000000000000 100 0 0 10 0",
    "   1: 0100007F:1F90 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 2002 1 0000000000000000 100 0 0 10 0",
    "   2: 00000000:01BB 00000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 3003 1 0000000000000000 100 0 0 10 0",
    "   3: 0100007F:1F90 0100007F:9999 01 00000000:00000000 00:00000000 00000000     0        0 4004 1 0000000000000000 100 0 0 10 0",
]
PROC_UDP = [
    "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode",
    "   0: 00000000:1435 00000000:0000 07 00000000:00000000 00:00000000 00000000     0        0 5005 2 0000000000000000 0",
]
PROC_TCP6 = [
    "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode",
    "   0: 00000000000000000000000001000000:0050 00000000000000000000000000000000:0000 0A 00000000:00000000 00:00000000 00000000     0        0 6006 1 0000000000000000 100 0 0 10 0",
]
PROC_NET = {"tcp": PROC_TCP, "tcp6": PROC_TCP6, "udp": PROC_UDP, "udp6": []}
PUBLICADAS_PORTAS = [
    {"porta": 80, "protocolo": "tcp", "container": "proxy", "porta_interna": 8080},
]
PROCESSOS = {
    "1001": {"processo": "sshd", "pid": 812, "container_id": ""},
    "3003": {"processo": "nginx", "pid": 2210, "container_id": "abc"},
    "5005": {"processo": "avahi-daemon", "pid": 640, "container_id": ""},
}
CONTAINERS_POR_ID = {"abc": "proxy"}

sockets_saida = host_net.parse_sockets(PROC_NET)
publicadas_dict = {(p["porta"], p["protocolo"]): {"container": p["container"], "porta_interna": p["porta_interna"]} for p in PUBLICADAS_PORTAS}
escuta_saida = host_certs.identificar(sockets_saida, publicadas_dict, PROCESSOS, CONTAINERS_POR_ID)
tcp_portas = sorted({s["porta"] for s in sockets_saida if s["protocolo"] == "tcp"})
donos_saida = host_certs.donos_das_portas(
    set(tcp_portas), {porta: dados["container"] for (porta, _), dados in publicadas_dict.items()})
rede = {
    "proc_net": PROC_NET,
    "publicadas": PUBLICADAS_PORTAS,
    "processos": PROCESSOS,
    "containers_por_id": CONTAINERS_POR_ID,
    "sockets": sockets_saida,
    "escuta": escuta_saida,
    "portas": tcp_portas,
    "donos": donos_saida,
}
destino_rede = os.path.join(RAIZ, "tests", "fixtures", "host_portas_casos.json")
with open(destino_rede, "w", encoding="utf-8") as f:
    json.dump(rede, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_rede}")
print("portas:", tcp_portas, "escuta:", len(escuta_saida))


# --- Cloudflare: GET /api/cloudflare (status), pelo próprio roteador do Python com config falsa ---
# Só lê: a resposta diz se há túnel e se há token guardado. O valor do token nunca sai.

import cloudflare_api as _cf  # noqa: E402

_TOKEN_FALSO = "token-ci-falso-nunca-real-0123456789"
CF_CASOS = [
    {"nome": "túnel e token guardados", "dominio": "exemplo.test",
     "cfg": {"exposure": "tunnel", "cloudflare_tunnel_token": "tunel-falso", "cloudflare_api_token": _TOKEN_FALSO}},
    {"nome": "sem token da API", "dominio": "exemplo.test",
     "cfg": {"exposure": "tunnel", "cloudflare_tunnel_token": "tunel-falso"}},
    {"nome": "exposição direta", "dominio": "exemplo.test",
     "cfg": {"exposure": "direct", "cloudflare_tunnel_token": "tunel-falso", "cloudflare_api_token": _TOKEN_FALSO}},
    {"nome": "sem domínio", "dominio": "",
     "cfg": {"exposure": "tunnel", "cloudflare_tunnel_token": "tunel-falso", "cloudflare_api_token": _TOKEN_FALSO}},
]


def _status_de(caso):
    roteador = _cf.router(
        require_admin=lambda request: None,
        get_config=lambda: dict(caso["cfg"]),
        set_config=lambda values: None,
        domain=lambda: caso["dominio"],
        log=lambda *a: None,
    )
    rota = next(r for r in roteador.routes if getattr(r, "path", "") == "/api/cloudflare" and "GET" in r.methods)
    return rota.endpoint(None)


cf_saida = [{**c, "resultado": _status_de(c)} for c in CF_CASOS]
for c in cf_saida:
    assert _TOKEN_FALSO not in json.dumps(c["resultado"]), "token vazou na resposta"
destino_cf = os.path.join(RAIZ, "tests", "fixtures", "cloudflare_status_casos.json")
with open(destino_cf, "w", encoding="utf-8") as f:
    json.dump({"casos": cf_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_cf}")


# --- DNS: GET /api/dns/status, pela função real de api/dns.py com AdGuard e Pi-hole falsos (HTTP local) ---

import asyncio as _asyncio  # noqa: E402
import http.server as _hs  # noqa: E402
import threading as _th  # noqa: E402


class _DnsFalso(_hs.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/control/status"):
            codigo = 200
        elif self.path.startswith("/admin/api.php"):
            codigo = 503
        else:
            codigo = 404
        self.send_response(codigo)
        self.end_headers()

    def log_message(self, *a):
        pass


_servidor = _hs.HTTPServer(("127.0.0.1", 0), _DnsFalso)
_th.Thread(target=_servidor.serve_forever, daemon=True).start()
_porta = _servidor.server_address[1]

import api.dns as _dns  # noqa: E402

DNS_CASOS = [
    {"nome": "sem DNS_API_URL", "url": "", "tipo": "adguard"},
    {"nome": "AdGuard no ar", "url": f"http://127.0.0.1:{_porta}", "tipo": "adguard", "entrada": 200},
    {"nome": "Pi-hole com erro", "url": f"http://127.0.0.1:{_porta}", "tipo": "pihole", "entrada": 503},
    {"nome": "serviço fora do ar", "url": "http://127.0.0.1:1", "tipo": "adguard", "entrada": "erro"},
]
dns_saida = []
for caso in DNS_CASOS:
    os.environ["DNS_API_URL"] = caso["url"]
    os.environ["DNS_TYPE"] = caso["tipo"]
    if not caso["url"]:
        os.environ.pop("DNS_API_URL", None)
    resultado = _asyncio.run(_dns._fetch_dns_status())
    dns_saida.append({**caso, "resultado": resultado})
_servidor.shutdown()
destino_dns = os.path.join(RAIZ, "tests", "fixtures", "dns_status_casos.json")
with open(destino_dns, "w", encoding="utf-8") as f:
    json.dump({"casos": dns_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_dns}")


# --- Túnel: motivo de recusa a partir das linhas de log do cloudflared (infra_apply._TUNNEL_LOGS) ---
# Um token de teste aparece nas linhas de propósito: a saída do parser não pode conter o token.

import infra_apply as _ia  # noqa: E402

_TOKEN_TUNEL_FALSO = "eyJ0ZXN0ZSI6InRva2VuLWNpLWZhbHNvIn0"
TUNEL_CASOS = [
    {"nome": "recusa de token por último", "logs": f"starting tunnel\nUnauthorized: token is not valid {_TOKEN_TUNEL_FALSO}\n"},
    {"nome": "falha de rede depois de recusa", "logs": "Unauthorized\nedge discovery: error dialing\n"},
    {"nome": "só rede", "logs": "Could not lookup srv record\nfailed to dial 1.2.3.4\n"},
    {"nome": "sem motivo conhecido", "logs": "Registered tunnel connection\n"},
    {"nome": "sem log", "logs": ""},
]


def _motivo(logs):
    achados = [m.lastgroup for m in _ia._TUNNEL_LOGS.finditer(logs)]
    return achados[-1] if achados else "connecting"


tunel_saida = [{**c, "resultado": _motivo(c["logs"])} for c in TUNEL_CASOS]
for c in tunel_saida:
    assert _TOKEN_TUNEL_FALSO not in json.dumps(c["resultado"]), "token no resultado"
destino_tunel = os.path.join(RAIZ, "tests", "fixtures", "tunel_motivo_casos.json")
with open(destino_tunel, "w", encoding="utf-8") as f:
    json.dump({"casos": tunel_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_tunel}")


# --- Estado do túnel (GET /api/setup/tunnel): infra_apply.tunnel_state com Docker e métricas falsos ---

_CF_NOME = _ia.CLOUDFLARED_CONTAINER


class _ContainerFalso:
    def __init__(self, status, logs):
        self.status = status
        self._logs = logs.encode()

    def logs(self, tail=200):
        return self._logs


class _ContainersFalsos:
    def __init__(self, c):
        self._c = c

    def get(self, nome):
        if self._c is None or nome != _CF_NOME:
            raise docker.errors.NotFound("não instalado (falso)")
        return self._c


class _DockerFalso:
    def __init__(self, c):
        self.containers = _ContainersFalsos(c)


ESTADO_CASOS = [
    {"nome": "cloudflared não instalado", "container": None, "conexoes": 0},
    {"nome": "rodando com conexões", "container": ("running", "Registered tunnel connection"), "conexoes": 4},
    {"nome": "rodando sem conexão e token recusado", "container": ("running", "Unauthorized: token is not valid"), "conexoes": 0},
    {"nome": "parado com falha de rede", "container": ("exited", "Could not lookup srv record"), "conexoes": 0},
    {"nome": "rodando, ainda conectando", "container": ("running", "starting tunnel"), "conexoes": 0},
]


def _estado_de(caso):
    original_docker = _ia.docker.from_env
    original_conn = _ia._tunnel_connections
    c = None if caso["container"] is None else _ContainerFalso(*caso["container"])
    _ia.docker.from_env = lambda **_: _DockerFalso(c)
    _ia._tunnel_connections = lambda: caso["conexoes"]
    try:
        return _ia.tunnel_state()
    finally:
        _ia.docker.from_env = original_docker
        _ia._tunnel_connections = original_conn


estado_saida = [{**c, "resultado": _estado_de(c)} for c in ESTADO_CASOS]
destino_estado = os.path.join(RAIZ, "tests", "fixtures", "tunel_estado_casos.json")
with open(destino_estado, "w", encoding="utf-8") as f:
    json.dump({"casos": estado_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_estado}")


# --- Detalhe de uma versão (parte de /api/apps/{name}/versions): _version_detail com os textos do compose injetados ---
# Os textos de compose (git show) entram como dados; a lógica é a de main._version_detail.

import version_notes as _vn  # noqa: E402

GIT_USER = "VerticeLab"
COMPOSE_A = "services:\n  web:\n    image: nginx:1.25\n"
COMPOSE_B = "services:\n  web:\n    image: nginx:1.27\n  cache:\n    image: redis:7\n"
COMPOSE_ORDEM = "services:\n    zeta:\n        image: redis:7\n    alfa:\n        image: nginx:1.27\n"
DETALHE_CASOS = [
    {
        "nome": "ordem do compose com indentação de 4 espaços",
        "version": {"sha": "d" * 40, "subject": "Git publica app", "author": "alguém", "body": ""},
        "compose": COMPOSE_ORDEM, "compose_antiga": None, "tem_antiga": False,
    },
    {
        "nome": "versão com notas e mudança",
        "version": {"sha": "b" * 40, "subject": "Painel atualiza app", "author": GIT_USER,
                    "body": "Por: Jeferson\nOrigem: Painel\nInstalado: web=nginx:1.25\nEntrando: web: nginx:1.27\n"},
        "compose": COMPOSE_B, "compose_antiga": COMPOSE_A, "tem_antiga": True,
    },
    {
        "nome": "commit sem notas, primeira versão",
        "version": {"sha": "c" * 40, "subject": "Git publica app", "author": "alguém", "body": ""},
        "compose": COMPOSE_A, "compose_antiga": None, "tem_antiga": False,
    },
]


def _detalhe(caso):
    v = caso["version"]
    notes = _vn.parse(v["body"])
    text = caso["compose"]
    recorded = dict(item.partition(": ")[::2] for item in notes["entering"])
    subject = v["subject"]
    origin = notes["origin"] or ("Loja" if " publica " in subject else "Atualização" if " atualiza " in subject
                                 else "Painel" if v["author"] == GIT_USER else "Git")
    return {
        "by": notes["by"] or v["author"],
        "origin": origin,
        "images": [{"service": s, "image": ref, "digest": recorded.get(s, ref).partition("@")[2]}
                   for s, ref in _vn.images(text).items()],
        "installed": notes["installed"],
        "changes": _vn.changes(caso["compose_antiga"], text) if caso["tem_antiga"] else [],
    }


det_saida = [{**c, "resultado": _detalhe(c)} for c in DETALHE_CASOS]
destino_det = os.path.join(RAIZ, "tests", "fixtures", "versao_detalhe_casos.json")
with open(destino_det, "w", encoding="utf-8") as f:
    json.dump({"casos": det_saida}, f, ensure_ascii=False, indent=2)
    f.write("\n")
print(f"fixture gravada: {destino_det}")
