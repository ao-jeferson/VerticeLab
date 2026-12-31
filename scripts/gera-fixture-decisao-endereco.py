"""Gera tests/fixtures/app_endereco_decisao_casos.json chamando app_public_address REAL de app/main.py.

Sem Docker, sem rede e sem configurações reais: o cache, o cliente HTTP, o Traefik, as configurações
e o problema do container são substituídos por mocks. Também grava as entradas da decisão (rotas do
Traefik, problema do container, alcance, código final e exposição) para a versão Rust comparar.
Rodar a partir da raiz do repositório: python3 scripts/gera-fixture-decisao-endereco.py
"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import httpx  # noqa: E402
import main  # noqa: E402
import app_address  # noqa: E402

HOST = "app.exemplo.com"
DOMINIO = "exemplo.com"


class Resp:
    def __init__(self, status=200, corpo=None):
        self.status_code = status
        self.headers = {}
        self.is_redirect = False
        self._corpo = corpo

    def json(self):
        return self._corpo

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPError("erro de status")


class ClienteFalso:
    mapa = {}

    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, **k):
        r = ClienteFalso.mapa.get(url)
        if r is None:
            raise httpx.ConnectError("sem resposta no teste")
        if isinstance(r, Exception):
            raise r
        return r


def rota_ativa(host):
    return [{"provider": "docker", "name": "meuapp@docker", "rule": f"Host(`{host}`)", "status": "enabled",
             "middlewares": []}]


def cenarios():
    boot = main.BOOT_ID
    trf = f"{main.TRAEFIK_API_URL}/api/http/routers"
    prova = f"https://{HOST}/.well-known/verticelab"
    raiz = f"https://{HOST}/"
    ok_boot = Resp(200, {"boot_id": boot})
    return [
        ("traefik fora do ar", {trf: httpx.ConnectError("sem traefik")}, "", "direct"),
        ("rota ausente", {trf: Resp(200, [])}, "", "direct"),
        ("rota ausente e container iniciando", {trf: Resp(200, [])}, "O app ainda está iniciando.", "direct"),
        ("rota recusada pelo Traefik", {trf: Resp(200, [{"provider": "docker", "name": "meuapp@docker", "rule": f"Host(`{HOST}`)", "status": "disabled", "error": ["porta duplicada"]}])}, "", "direct"),
        ("no ar, código 200", {trf: Resp(200, rota_ativa(HOST)), prova: ok_boot, raiz: Resp(200)}, "", "direct"),
        ("no ar, código 503 do app", {trf: Resp(200, rota_ativa(HOST)), prova: ok_boot, raiz: Resp(503)}, "", "direct"),
        ("no ar, sem resposta do app", {trf: Resp(200, rota_ativa(HOST)), prova: ok_boot, raiz: httpx.ReadError("cortado")}, "", "direct"),
        ("leva a outro servidor, DNS direto", {trf: Resp(200, rota_ativa(HOST)), prova: Resp(200, {"boot_id": "outro"})}, "", "direct"),
        ("não abre, túnel da Cloudflare", {trf: Resp(200, rota_ativa(HOST)), prova: Resp(502)}, "", "tunnel"),
        ("sem confirmação (tempo esgotado)", {trf: Resp(200, rota_ativa(HOST)), prova: httpx.TimeoutException("demorou")}, "", "direct"),
        ("configuração ilegível cai no túnel", {trf: Resp(200, rota_ativa(HOST)), prova: Resp(200, {"boot_id": "outro"})}, "", "erro"),
    ]


def gerar():
    saida = []
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp) / main.APPS_DIR / "meuapp"
        pasta.mkdir(parents=True)
        (pasta / "docker-compose.yml").write_text(
            "services:\n  meuapp:\n    image: x\n    labels:\n      traefik.http.routers.meuapp.rule: \"Host(`" + HOST + "`)\"\n",
            encoding="utf-8")
        for titulo, mapa, msg_container, expo in cenarios():
            ClienteFalso.mapa = mapa

            async def cache(chave, ttl, fn):
                return await fn()

            def db(fn):
                if expo == "erro":
                    raise RuntimeError("configuração indisponível")
                return {"exposure": "direct" if expo == "direct" else "tunnel"}

            with mock.patch.object(main, "REPO_DIR", Path(tmp)), mock.patch.object(main, "DOMAIN", DOMINIO), \
                 mock.patch.object(main, "_require_admin", lambda request: None), \
                 mock.patch.object(main, "_cached_async", new=cache), mock.patch.object(main, "_db", side_effect=db), \
                 mock.patch.object(main, "_container_problem", lambda name: msg_container), \
                 mock.patch.object(main.httpx, "AsyncClient", ClienteFalso):
                resultado = asyncio.run(main.app_public_address("meuapp", request=None))
                # Entradas da decisão, pelas mesmas chamadas que a rota faz.
                routers_bruto = mapa[f"{main.TRAEFIK_API_URL}/api/http/routers"]
                roteadores = None if isinstance(routers_bruto, Exception) else routers_bruto._corpo
                alcance = asyncio.run(app_address.reach(ClienteFalso(), HOST, main.BOOT_ID))
                codigo = None
                if alcance == "here":
                    r = mapa.get(f"https://{HOST}/")
                    codigo = 504 if isinstance(r, Exception) or r is None else r.status_code
            saida.append({
                "titulo": titulo,
                "entrada": {"host": HOST, "roteadores": roteadores, "problema_container": msg_container,
                            "alcance": alcance, "direto": expo == "direct", "codigo_final": codigo},
                "resultado": resultado,
            })
    return {"boot_id": main.BOOT_ID, "casos": saida}


if __name__ == "__main__":
    dados = gerar()
    destino = RAIZ / "tests" / "fixtures" / "app_endereco_decisao_casos.json"
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"gravado {destino}: {len(dados['casos'])} casos")
    for c in dados["casos"]:
        print(" ", c["titulo"], "->", c["resultado"]["state"], "|", c["resultado"]["message"][:90])
