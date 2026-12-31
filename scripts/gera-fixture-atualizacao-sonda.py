"""Gera as fixtures do passo (3) do diagnóstico, com o Python real:
- tests/fixtures/app_update_visao_casos.json: app_update.overview e _view com estado e imagens falsos.
- tests/fixtures/app_diagnostico_sonda_casos.json: app_diagnosis.probe_port contra sockets locais de verdade.
Nada sai da máquina: sem Docker, sem registro, sem rede externa. Rodar a partir da raiz do repositório.
"""
import json
import pathlib
import socket
import sys

raiz = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(raiz / "app"))
import app_update  # noqa: E402
import app_diagnosis  # noqa: E402

TESTES = raiz / "tests" / "fixtures"


def chave(servico, alvo):
    return f"{servico['image']}:{alvo['tag']}@{alvo['digest']}"


def alvo(tag, digest):
    return {"tag": tag, "digest": digest}


def servico(nome, imagem, maior=None, menor=None):
    return {"service": nome, "image": imagem, "major": maior, "minor": menor}


# Casos do estado do app_update: cada um vira um estado salvo e uma lista de apps conhecidos.
s_menor = servico("web", "nginx", menor=alvo("1.1", "sha256:a"))
s_maior = servico("web", "nginx", maior=alvo("2.0", "sha256:b"))
s_ambos = servico("web", "nginx", maior=alvo("2.0", "sha256:b"), menor=alvo("1.1", "sha256:a"))
s_nada = servico("web", "nginx")
chave_menor = chave(s_menor, alvo("1.1", "sha256:a"))
chave_maior = chave(s_maior, alvo("2.0", "sha256:b"))

casos_estado = [
    ("app sem estado salvo", {"apps": {}}, ["app-novo"]),
    ("versão menor nova", {"apps": {"app1": {"services": [s_menor], "ignored": [], "failed": [], "auto": False,
                                              "checked_at": 1700000000.0, "last": None}}}, ["app1"]),
    ("versão menor ignorada", {"apps": {"app1": {"services": [s_menor], "ignored": [chave_menor], "failed": [], "auto": True,
                                                  "checked_at": 1700000000.0, "last": {"state": "ok"}}}}, ["app1"]),
    ("só versão principal nova", {"apps": {"app1": {"services": [s_maior], "ignored": [], "failed": [], "auto": False}}}, ["app1"]),
    ("principal e menor, menor já falhou", {"apps": {"app1": {"services": [s_ambos], "ignored": [], "failed": [chave_menor], "auto": False}}}, ["app1"]),
    ("principal ignorada, sem menor", {"apps": {"app1": {"services": [s_maior], "ignored": [chave_maior], "failed": [], "auto": False}}}, ["app1"]),
    ("sem nenhuma versão nova", {"apps": {"app1": {"services": [s_nada], "ignored": [], "failed": [], "auto": False}}}, ["app1"]),
    ("dois apps, um sem estado", {"apps": {"app1": {"services": [s_menor], "ignored": [], "failed": [], "auto": True}}}, ["app1", "app2"]),
]


class GitFalso:
    def __init__(self, apps):
        self._apps = apps

    def images(self):
        return {a: {} for a in self._apps}


def visao_completa(estado):
    # app_update._view por app: o que a tela de atualização lê de cada um.
    return {a: app_update._view(s) for a, s in estado["apps"].items()}


casos_update = []
for titulo, estado, apps in casos_estado:
    app_update._load = lambda e=estado: e
    app_update._git = GitFalso(apps)
    resultado = app_update.overview()
    completa = {a: app_update._view(estado["apps"].get(a, {})) for a in apps}
    casos_update.append({"titulo": titulo, "estado": estado, "apps": apps,
                         "resultado": resultado, "visao_completa": completa})

(TESTES / "app_update_visao_casos.json").write_text(
    json.dumps({"casos": casos_update}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("app_update: gravado", len(casos_update), "casos")


# Sonda da porta: cenários com sockets de verdade. "{PORTA}" vira a porta do ouvinte ou uma porta fechada.
def porta_fechada():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    porta = s.getsockname()[1]
    s.close()
    return porta


cenarios = [
    ("ouvinte aceita", True, ["127.0.0.1"], ["{PORTA}/tcp"]),
    ("porta fechada recusa", False, ["127.0.0.1"], ["{PORTA}/tcp"]),
    ("sem porta tcp", True, ["127.0.0.1"], ["53/udp"]),
    ("sem IP em nenhuma rede", True, [""], ["{PORTA}/tcp"]),
    ("primeira rede sem IP e a segunda ouve", True, ["", "127.0.0.1"], ["{PORTA}/tcp"]),
    ("porta fechada e rede sem IP", False, ["", "127.0.0.1"], ["{PORTA}/tcp"]),
]

casos_sonda = []
for titulo, ouve, ips, portas in cenarios:
    ouvinte = None
    if ouve:
        ouvinte = socket.socket()
        ouvinte.bind(("127.0.0.1", 0))
        ouvinte.listen(5)
        porta = ouvinte.getsockname()[1]
    else:
        porta = porta_fechada()
    expostas = {p.replace("{PORTA}", str(porta)): {} for p in portas}
    redes = {f"rede{i}": {"IPAddress": ip} for i, ip in enumerate(ips)}
    atributos = {"Config": {"ExposedPorts": expostas}}
    resultado = app_diagnosis.probe_port(atributos, redes)
    if ouvinte:
        ouvinte.close()
    casos_sonda.append({"titulo": titulo, "ouvinte": ouve, "redes_ip": ips, "portas": portas, "resultado": resultado})

(TESTES / "app_diagnostico_sonda_casos.json").write_text(
    json.dumps({"casos": casos_sonda}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("sonda: gravado", len(casos_sonda), "casos")
for c in casos_sonda:
    print(" ", c["titulo"], "->", c["resultado"])
