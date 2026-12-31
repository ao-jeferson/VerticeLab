"""Gera tests/fixtures/app_endereco_casos.json com as funções de app/app_address.py, sem rede.
- reach: o código real do Python com um cliente httpx falso que devolve respostas e erros prontos.
- container_problem e fix_help: chamadas diretas.
Rodar a partir da raiz do repositório.
"""
import asyncio
import json
import pathlib
import sys

raiz = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(raiz / "app"))
import httpx  # noqa: E402
import app_address  # noqa: E402

BOOT = "boot-teste"


class Resp:
    def __init__(self, status, headers=None, corpo=None, corpo_invalido=False):
        self.status_code = status
        self.headers = headers or {}
        self._corpo = corpo
        self._invalido = corpo_invalido

    @property
    def is_redirect(self):
        return self.status_code in (301, 302, 303, 307, 308) and "location" in self.headers

    def json(self):
        if self._invalido:
            raise ValueError("não é JSON")
        return self._corpo


class ClienteFalso:
    def __init__(self, resultado):
        self._r = resultado

    async def get(self, url):
        if isinstance(self._r, Exception):
            raise self._r
        return self._r


def classifica(resultado):
    return asyncio.run(app_address.reach(ClienteFalso(resultado), "app.exemplo.com", BOOT))


casos_reach = []
def caso(titulo, resultado):
    if isinstance(resultado, Exception):
        entrada = {"erro": type(resultado).__name__}
    else:
        entrada = {"status": resultado.status_code, "location": resultado.headers.get("location"),
                   "cf_mitigated": "cf-mitigated" in resultado.headers,
                   "corpo": None if resultado._invalido else resultado._corpo,
                   "corpo_invalido": resultado._invalido}
    casos_reach.append({"titulo": titulo, "entrada": entrada, "resultado": classifica(resultado)})

caso("boot certo no caminho de prova", Resp(200, corpo={"boot_id": BOOT}))
caso("200 com outro boot (outro servidor)", Resp(200, corpo={"boot_id": "outro"}))
caso("200 com corpo que não é JSON", Resp(200, corpo_invalido=True))
caso("200 com JSON que não é objeto", Resp(200, corpo=["x"]))
caso("login da Cloudflare antes do app", Resp(302, headers={"location": "https://equipe.cloudflareaccess.com/login"}))
caso("redirecionamento para outro site", Resp(302, headers={"location": "https://outro.exemplo.com/"}))
caso("bloqueio do Cloudflare (cf-mitigated)", Resp(200, headers={"cf-mitigated": "challenge"}, corpo_invalido=True))
caso("403 do outro lado", Resp(403))
caso("429 do outro lado", Resp(429))
caso("502 do proxy", Resp(502))
caso("503 do proxy", Resp(503))
caso("404 de outro servidor", Resp(404))
caso("tempo esgotado", httpx.TimeoutException("demorou"))
caso("erro de conexão ou certificado", httpx.ConnectError("sem conexão"))

casos_container = []
def cont(titulo, attrs):
    casos_container.append({"titulo": titulo, "attrs": attrs, "resultado": app_address.container_problem(attrs)})

cont("container não encontrado", None)
cont("parado", {"State": {"Status": "exited"}, "NetworkSettings": {"Networks": {"proxy": {}}}})
cont("ainda iniciando", {"State": {"Status": "running", "Health": {"Status": "starting"}}, "NetworkSettings": {"Networks": {"proxy": {}}}})
cont("com falha de saúde", {"State": {"Status": "running", "Health": {"Status": "unhealthy"}}, "NetworkSettings": {"Networks": {"proxy": {}}}})
cont("fora da rede proxy", {"State": {"Status": "running"}, "NetworkSettings": {"Networks": {"interna": {}}}})
cont("no ar e na rede proxy", {"State": {"Status": "running", "Health": {"Status": "healthy"}}, "NetworkSettings": {"Networks": {"proxy": {}}}})

casos_ajuda = [
    {"host": "app.exemplo.com", "direto": True, "resultado": app_address.fix_help("app.exemplo.com", True)},
    {"host": "app.exemplo.com", "direto": False, "resultado": app_address.fix_help("app.exemplo.com", False)},
]

saida = {"reach": casos_reach, "container": casos_container, "ajuda": casos_ajuda, "boot_id": BOOT}
destino = raiz / "tests" / "fixtures" / "app_endereco_casos.json"
destino.write_text(json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("gravado:", len(casos_reach), "reach,", len(casos_container), "container,", len(casos_ajuda), "ajuda")
for c in casos_reach:
    print(" ", c["titulo"], "->", c["resultado"])
