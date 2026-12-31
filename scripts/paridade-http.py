#!/usr/bin/env python3
"""Harness de paridade HTTP: Python direto contra Rust na frente, rota a rota.

Compara status e corpo JSON inteiro das duas respostas, com máscara para
campo volátil (relógio, uso de CPU/memória, tempo ligado). Rota liberada é
comparada como o dono usa: pela frente. Rota pendente é comparada com o
cabeçalho X-VerticeLab-Paridade: rust, que só funciona com
VERTICELAB_PARIDADE=1 no Rust (CI), para o Rust responder a rota que ainda
não foi liberada sem mudar o comportamento normal.

Uso no CI (docker-rust.yml), depois do login completo:
    VERTICELAB_PARIDADE_USUARIO=admin VERTICELAB_PARIDADE_SENHA=... \
    python3 scripts/paridade-http.py \
        --python http://127.0.0.1:8000 --rust http://127.0.0.1:8100

Sai com código 1 se alguma rota exigida divergir. Rota observada só relata.
"""

import argparse
import secrets
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

# Leitura liberada ou candidata desta etapa: divergência reprova.
EXIGIDAS = [
    "/api/catalog",
    "/api/disks/smart",
    "/api/host/volumes",
    "/api/shortcuts",
    "/api/widgets",
    "/api/containers",
    # [R3] Leituras puras restantes (rerun CI).
    "/api/system",
    "/api/system/sensors",
    "/api/host/release-notes",
    "/api/weather",
    "/api/todos",
    "/api/groups",
    "/api/home-layout",
    "/api/routes",
    "/api/network",
    "/api/network/diagram",
    "/api/dns/status",
    "/api/settings/network",
    "/api/metrics",
    "/api/metrics?period=7d",
    "/api/metrics/apps",
    "/api/metrics/apps/verticelab-ui",
    "/api/activity?limit=5",
    "/api/containers/verticelab-rust/logs?tail=10",
    "/api/containers/verticelab-ui/inspect",
    # Erros iguais nos dois lados.
    "/api/containers/naoexiste-paridade/logs",
    "/api/containers/naoexiste-paridade/inspect",
    "/api/containers/verticelab-ui/logs?tail=5",
    "/api/metrics?period=1h",
    "/api/metrics/apps/nome%20invalido",
    "/api/activity?limit=-1",
    "/api/activity?search=" + "x" * 81,
]
# Candidata seguinte: relata a divergência sem reprovar, até ter paridade.
# /api/history lê o clone GitOps em /tmp, que cada container tem o seu:
# fica pendente até o clone morar em lugar compartilhado. Sugestões do
# catálogo são sorteio a cada chamada: sem paridade exata possível, ficam
# no Python (e a rota pendente não cai no curinga liberado do catálogo).
OBSERVADAS = [
    "/api/history",
]

# Métricas: o Rust descarrega o que amostrou ao ler; chamando ele primeiro,
# o Python lê o mesmo banco já descarregado e os dois veem a mesma série.
ORDEM_INVERTIDA = ("/api/metrics",)

# [R2] Leituras de widgets: rotas com :id, comparadas com widget semeado.
WIDGET_ROTAS = ["weather", "feed", "minecraft", "calendar", "trello",
                "rates", "uptime-kuma", "github", "vikunja"]

# [R8] Arquivos (GET /api/files): só administrador. A pasta de teste e o link vêm do
# override do CI (infra/ci-paridade.yml). Pedidos ruins também precisam bater com o Python.
ARQUIVOS_TESTE = "/srv/stacks/paridade-teste"  # criada no CI; /srv/stacks é a raiz liberada por padrão
ARQUIVOS = [
    f"/api/files?path={ARQUIVOS_TESTE}",
    f"/api/files?path={ARQUIVOS_TESTE}/app",
    f"/api/files?path={ARQUIVOS_TESTE}/../../etc",
    f"/api/files?path={ARQUIVOS_TESTE}/link-fora",
    f"/api/files?path={ARQUIVOS_TESTE}/nao-existe",
    f"/api/files/content?path={ARQUIVOS_TESTE}/app/compose.yml",
    f"/api/files/content?path={ARQUIVOS_TESTE}/app/.env",
    f"/api/files/content?path={ARQUIVOS_TESTE}/link-fora",
    f"/api/files/image?path={ARQUIVOS_TESTE}/app/compose.yml",
    f"/api/files/image?path={ARQUIVOS_TESTE}/app/.env",
    f"/api/files/size?path={ARQUIVOS_TESTE}",
    f"/api/files/duplicates?path={ARQUIVOS_TESTE}",
    f"/api/files/download?path={ARQUIVOS_TESTE}/app/.env",
    f"/api/files/download?path={ARQUIVOS_TESTE}/nao-existe",
]

# Campo que muda entre duas chamadas seguidas não é divergência de paridade.
VOLATEIS = {
    "cpu", "cpu_percent", "cpuPercent", "memory", "memory_percent", "mem_percent",
    "uptime", "uptime_seconds", "load", "load1", "load5", "load15",
    "temperature", "temp", "fan", "rpm", "now", "timestamp", "time",
    "generated_at", "checked_at", "updated_at", "finished", "started_at",
    "rx", "tx", "download", "upload",
    # Quando o dado externo foi lido e o tempo agora: muda entre chamadas.
    # A conversão da previsão é provada por fixture; aqui vale a forma.
    "at", "feels_like", "humidity", "wind_kmh", "code", "is_day",
    "max", "min", "rain",
    # [R3] Leitura instantânea do host/rede e o relógio da série: muda entre
    # chamadas. Nome, modelo, rótulo, total e estrutura continuam exatos.
    "load_1m", "cpu_percent_est", "sampled_at", "temp_c", "mem_used_gb",
    "disk_used_gb", "used_gb", "percent", "rx_bps", "tx_bps",
    "rx_total_gb", "tx_total_gb", "memory_mb", "desc", "t", "end",
}


def mascara(valor, contexto=""):
    """Troca campo volátil por marcador e ordena lista de objetos por nome/id.

    Em /api/metrics, cpu/memory/rx/tx são nomes de métrica dentro de
    "series" e do resumo de cada app: ali nada é mascarado, a série inteira
    é comparada (a ordem invertida faz os dois lerem o mesmo banco).
    """
    if isinstance(valor, dict):
        if contexto == "series":
            return {k: mascara(v, "resumo") for k, v in valor.items()}
        if contexto == "resumo":
            return {k: mascara(v, "resumo") for k, v in valor.items()}
        return {k: ("<volátil>" if k in VOLATEIS and not (k in ("cpu", "memory", "rx", "tx", "temp", "swap", "io") and "app" in valor)
                    else mascara(v, "series" if k == "series" else "resumo" if "app" in valor else ""))
                for k, v in valor.items()}
    if isinstance(valor, list):
        itens = [mascara(v, contexto) for v in valor]
        if itens and all(isinstance(v, dict) for v in itens):
            itens.sort(key=lambda v: json.dumps(
                {k: v.get(k) for k in ("name", "id", "path") if k in v}, sort_keys=True))
        return itens
    return valor


def diferencas(a, b, caminho="$"):
    """Lista curta de onde os dois JSON diferem, para o log do CI ser legível."""
    if type(a) is not type(b):
        return [f"{caminho}: tipo {type(a).__name__} != {type(b).__name__}"]
    if isinstance(a, dict):
        saida = []
        for chave in sorted(set(a) | set(b)):
            if chave not in a:
                saida.append(f"{caminho}.{chave}: só no Rust")
            elif chave not in b:
                saida.append(f"{caminho}.{chave}: só no Python")
            else:
                saida += diferencas(a[chave], b[chave], f"{caminho}.{chave}")
        return saida[:20]
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{caminho}: {len(a)} itens no Python, {len(b)} no Rust"]
        saida = []
        for i, (x, y) in enumerate(zip(a, b)):
            saida += diferencas(x, y, f"{caminho}[{i}]")
        return saida[:20]
    if a != b:
        return [f"{caminho}: {a!r} != {b!r}"]
    return []


def prova(cabecalhos, resposta_headers, caminho):
    """Sem a prova de que o Rust respondeu, a comparação não vale: o Python responderia igual.

    Quando a chamada pede o lado Rust (cabeçalho de paridade), a resposta tem de trazer
    X-VerticeLab-Respondeu: rust. Reprova em vez de comparar o Python com ele mesmo.
    """
    if (cabecalhos or {}).get("X-VerticeLab-Paridade") != "rust":
        return
    if resposta_headers.get("X-VerticeLab-Respondeu") != "rust":
        raise AssertionError(f"{caminho} não foi respondido pelo Rust (sem X-VerticeLab-Respondeu)")


class Cliente:
    def pede_bruto(self, caminho, metodo, dados, cabecalhos=None):
        """Corpo cru (imagem) com o tipo dele; devolve (status, texto) como pede()."""
        req = urllib.request.Request(self.base + caminho, data=dados, method=metodo)
        req.add_header("Content-Type", "application/octet-stream")
        for nome, valor in (cabecalhos or {}).items():
            req.add_header(nome, valor)
        try:
            with self.abridor.open(req, timeout=30) as resp:
                prova(cabecalhos, resp.headers, caminho)
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            prova(cabecalhos, e.headers, caminho)
            return e.code, e.read().decode("utf-8", "replace")

    def __init__(self, base):
        self.base = base.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.abridor = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies))

    def pede(self, caminho, metodo="GET", corpo=None, cabecalhos=None):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(self.base + caminho, data=dados, method=metodo)
        if dados:
            req.add_header("Content-Type", "application/json")
        for nome, valor in (cabecalhos or {}).items():
            req.add_header(nome, valor)
        try:
            with self.abridor.open(req, timeout=30) as resp:
                prova(cabecalhos, resp.headers, caminho)
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            prova(cabecalhos, e.headers, caminho)
            return e.code, e.read().decode("utf-8", "replace")


# Erro do serviço externo que pode vir diferente entre as duas chamadas sem
# ser divergência: o GitHub limita o IP do CI no meio da comparação.
ERROS_EQUIVALENTES = [
    {"O GitHub não tem versão publicada neste repositório, ou ele é privado.",
     "O GitHub limitou as consultas agora. Tente mais tarde ou cadastre um token em Chaves e credenciais.",
     "O GitHub não respondeu. Confira a internet do servidor."},
]


def compara(python, rust, caminho):
    """Devolve (igual, detalhe). O Rust recebe o cabeçalho de paridade."""
    if caminho.startswith(ORDEM_INVERTIDA):
        status_rs, corpo_rs = rust.pede(caminho, cabecalhos={"X-VerticeLab-Paridade": "rust"})
        status_py, corpo_py = python.pede(caminho)
    else:
        status_py, corpo_py = python.pede(caminho)
        status_rs, corpo_rs = rust.pede(caminho, cabecalhos={"X-VerticeLab-Paridade": "rust"})
    if status_py == status_rs == 502:
        try:
            detalhes = {json.loads(corpo_py).get("detail"), json.loads(corpo_rs).get("detail")}
        except ValueError:
            detalhes = set()
        if any(detalhes <= grupo for grupo in ERROS_EQUIVALENTES):
            return True, ""
    if caminho.endswith("/github") and {status_py, status_rs} == {200, 502}:
        # Um lado leu a versão e o outro bateu no limite anônimo do GitHub:
        # o limite é do IP do CI, não divergência de rota.
        corpo_erro = corpo_py if status_py == 502 else corpo_rs
        try:
            if "limitou as consultas" in json.loads(corpo_erro).get("detail", ""):
                return True, ""
        except ValueError:
            pass
    if status_py != status_rs:
        return False, f"status {status_py} no Python, {status_rs} no Rust"
    try:
        json_py, json_rs = json.loads(corpo_py), json.loads(corpo_rs)
    except ValueError:
        return corpo_py == corpo_rs, "corpo não é JSON e difere"
    diffs = diferencas(mascara(json_py), mascara(json_rs))
    return not diffs, "; ".join(diffs)


def semeia_widgets(python):
    """Cria widgets pelo Python (arquivo compartilhado) e devolve (caminhos, ids).

    Endereço 127.0.0.1:9 é recusado igual nos dois (rede interna) ou não
    responde igual nos dois: o erro é determinístico, sem depender de
    serviço externo. Tempo, lugares, cotações e GitHub consultam o serviço
    real nos dois lados, com campo volátil mascarado.
    """
    sementes = [
        ("weather", {"kind": "weather", "place": {"name": "São Paulo", "region": "SP",
                                                  "lat": -23.55, "lon": -46.63}}),
        ("feed", {"kind": "feed", "target": "http://127.0.0.1:9/feed.xml"}),
        ("calendar", {"kind": "calendar", "target": "http://127.0.0.1:9/cal.ics"}),
        ("minecraft", {"kind": "minecraft", "target": "127.0.0.1:9"}),
        ("trello", {"kind": "trello", "target": "0123456789abcdef01234567"}),
        ("rates", {"kind": "rates"}),
        ("uptime-kuma", {"kind": "uptime-kuma", "target": "http://127.0.0.1:9/status/geral"}),
        ("github", {"kind": "github", "target": "verticelab/VerticeLab"}),
        ("vikunja", {"kind": "vikunja", "target": "https://vikunja.exemplo.com/projects/3"}),
        ("vikunja-invalido", {"kind": "vikunja", "target": "https://exemplo.com/tasks/3"}),
        ("notes", {"kind": "notes", "title": "paridade"}),
    ]
    ids = {}
    for nome, corpo in sementes:
        status, texto = python.pede("/api/widgets", "POST", corpo)
        if status != 200:
            print(f"semear widget {nome} falhou: {status} {texto}")
            return None, list(ids.values())
        ids[nome] = json.loads(texto)["id"]
    caminhos = [f"/api/widgets/{ids[rota]}/{rota}" for rota in WIDGET_ROTAS]
    caminhos.append(f"/api/widgets/{ids['vikunja-invalido']}/vikunja")
    # Tipo errado: o widget de notas não mostra nenhum destes dados (rates
    # não confere o tipo, como no Python, e fica fora daqui).
    caminhos += [f"/api/widgets/{ids['notes']}/{rota}" for rota in WIDGET_ROTAS if rota != "rates"]
    # Id que não existe: 404 igual nos dois.
    caminhos += [f"/api/widgets/naoexiste/{rota}" for rota in WIDGET_ROTAS]
    caminhos += ["/api/widgets/places?q=Sao", "/api/widgets/places?q=x", "/api/widgets/places"]
    return caminhos, list(ids.values())



USUARIO_COMUM = "paridade-comum"


def sucesso_com_itens(python):
    """Exige 200 com entradas na listagem de admin: dois erros iguais não contam como prova."""
    status, corpo = python.pede(ARQUIVOS[0])
    try:
        entradas = json.loads(corpo).get("entries", [])
    except ValueError:
        entradas = []
    ok = status == 200 and len(entradas) > 0
    print(f"{'ok  ' if ok else 'FALHA'} listagem de admin com itens: {status}, {len(entradas)} itens")
    return ok


def comum_recusado(python, rust, senha):
    """Usuário comum: a listagem é recusada igual nos dois lados (só administrador)."""
    criado, _ = python.pede("/api/users", "POST",
                            {"username": USUARIO_COMUM, "password": senha, "role": "user"})
    if criado != 200:
        print(f"FALHA criar usuário comum: {criado}")
        return False
    comum_py, comum_rs = Cliente(python.base), Cliente(rust.base)
    status, _ = comum_py.pede("/api/auth/login", "POST", {"username": USUARIO_COMUM, "password": senha})
    if status != 200:
        print(f"FALHA login do usuário comum no Python: {status}")
        return False
    for cookie in comum_py.cookies:
        comum_rs.cookies.set_cookie(cookie)
    ok = True
    for caminho in ARQUIVOS:
        s_py, _ = comum_py.pede(caminho)
        s_rs, _ = comum_rs.pede(caminho, cabecalhos={"X-VerticeLab-Paridade": "rust"})
        igual = s_py == s_rs == 403
        print(f"{'ok  ' if igual else 'FALHA'} usuário comum {caminho}: {s_py}/{s_rs}")
        ok = ok and igual
    python.pede(f"/api/users/{USUARIO_COMUM}", "DELETE")
    return ok

COMPARTILHAMENTO = "paridade-fotos"
SENHA_DAV = "senha-dav-paridade-12345"


def dav(base, caminho, metodo, usuario=None, senha=None, rust=False):
    """Pedido ao /dav sem sessão do painel, com Basic (ou sem credencial). Devolve (status, corpo bruto)."""
    req = urllib.request.Request(base.rstrip("/") + caminho, method=metodo)
    if usuario is not None:
        import base64
        cred = base64.b64encode(f"{usuario}:{senha}".encode()).decode()
        req.add_header("Authorization", f"Basic {cred}")
    if rust:
        req.add_header("X-VerticeLab-Paridade", "rust")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def mesmo_corpo(a, b):
    """Igual byte a byte, ou igual como JSON quando os dois são JSON."""
    if a == b:
        return True
    try:
        return json.loads(a) == json.loads(b)
    except ValueError:
        return False


def compara_dav(python_base, rust_base):
    """Autenticação, PROPFIND, GET e HEAD do /dav: os dois lados têm de responder igual."""
    ok = True
    casos = [
        ("PROPFIND", f"/dav/{COMPARTILHAMENTO}/", "ana", SENHA_DAV, True),
        ("PROPFIND", f"/dav/{COMPARTILHAMENTO}/app", "ana", SENHA_DAV, True),
        ("GET", f"/dav/{COMPARTILHAMENTO}/app/compose.yml", "ana", SENHA_DAV, True),
        ("HEAD", f"/dav/{COMPARTILHAMENTO}/app/compose.yml", "ana", SENHA_DAV, True),
        ("GET", f"/dav/{COMPARTILHAMENTO}/app/.env", "ana", SENHA_DAV, True),
        ("GET", f"/dav/{COMPARTILHAMENTO}/link-fora", "ana", SENHA_DAV, True),
        ("GET", f"/dav/{COMPARTILHAMENTO}/../../etc", "ana", SENHA_DAV, True),
        ("PROPFIND", f"/dav/{COMPARTILHAMENTO}/", "ana", "errada", True),
        ("PROPFIND", f"/dav/{COMPARTILHAMENTO}/", None, None, True),
        ("PROPFIND", f"/dav/{COMPARTILHAMENTO}/", "outro", SENHA_DAV, True),
    ]
    for metodo, caminho, usuario, senha, _ in casos:
        s_py, c_py = dav(python_base, caminho, metodo, usuario, senha)
        s_rs, c_rs = dav(rust_base, caminho, metodo, usuario, senha, rust=True)
        if metodo == "HEAD":
            igual = s_py == s_rs
        else:
            # Mesmo JSON, ordem das chaves livre: o Python escreve detail antes de code, o serde ordena.
            igual = s_py == s_rs and mesmo_corpo(c_py, c_rs)
        print(f"{'ok  ' if igual else 'FALHA'} dav {metodo} {caminho} ({usuario or 'sem credencial'}): {s_py}/{s_rs}")
        if not igual and metodo != "HEAD":
            # Diagnóstico: trecho dos dois corpos (o corpo não traz senha).
            print(f"     py: {c_py[:200]!r}")
            print(f"     rs: {c_rs[:200]!r}")
        ok = ok and igual
    return ok


def cria_compartilhamento(python, senha_admin):
    """Cria o disco de teste pela API do Python, apontando para a pasta de teste."""
    status, _ = python.pede("/api/files/shares", "POST", {
        "password": senha_admin, "name": COMPARTILHAMENTO, "path": ARQUIVOS_TESTE,
        "kind": "webdav", "read_only": True, "username": "ana", "share_password": SENHA_DAV,
    })
    return status == 200


def apaga_compartilhamento(python, senha_admin):
    python.pede("/api/files/shares/delete", "POST", {
        "password": senha_admin, "name": COMPARTILHAMENTO, "kind": "webdav"})

def semeia_leituras(python):
    """Grava pelo Python o que as leituras da [R3] leem do lugar compartilhado.

    Devolve True se semeou tudo. A limpeza fica em limpa_leituras.
    """
    sementes = [
        ("/api/todos", "POST", [{"text": "paridade", "done": True},
                                {"text": "outra tarefa", "done": False}]),
        ("/api/groups", "POST", {"name": "paridade", "containers": []}),
        ("/api/home-layout", "PUT", {"order": ["wiki", "jellyfin"],
                                     "groups": [{"id": "abc123", "name": "Casa", "keys": ["jellyfin"]}]}),
        ("/api/network/diagram", "PUT", {"devices": [
            {"id": "modem1", "name": "Modem", "kind": "modem", "ip": "192.168.0.1",
             "parent": "", "note": "", "group": "", "speed": "1G", "port": None,
             "trunk": False, "x": 10.0, "y": 20.0},
            {"id": "router1", "name": "Roteador", "kind": "router", "ip": "192.168.0.2",
             "parent": "modem1", "note": "sala", "group": "", "speed": "2.5G", "port": 1,
             "trunk": True, "x": None, "y": None},
        ]}),
    ]
    for caminho, metodo, corpo in sementes:
        status, texto = python.pede(caminho, metodo, corpo)
        if status != 200:
            print(f"semear {caminho} falhou: {status} {texto}")
            return False
    return True


def limpa_leituras(python):
    python.pede("/api/todos", "POST", [
        {"text": "Configurar Webhook GitHub \u2192 Komodo", "done": False},
        {"text": "Proteger rotas no Cloudflare Access", "done": False},
        {"text": "Agendar backup no Kopia", "done": False},
    ])
    python.pede("/api/groups/paridade", "DELETE")
    python.pede("/api/home-layout", "PUT", {"order": [], "groups": []})
    python.pede("/api/network/diagram", "PUT", {"devices": []})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default="http://127.0.0.1:8000")
    parser.add_argument("--rust", default="http://127.0.0.1:8100")
    parser.add_argument("--exigir", action="append", default=[],
                        help="rota extra que reprova se divergir")
    parser.add_argument("--observar", action="append", default=[],
                        help="rota extra só relatada")
    args = parser.parse_args()

    usuario = os.environ.get("VERTICELAB_PARIDADE_USUARIO", "admin")
    senha = os.environ.get("VERTICELAB_PARIDADE_SENHA", "")
    python, rust = Cliente(args.python), Cliente(args.rust)
    # A sessão gravada pelo Python vale nos dois; entra uma vez pelo Python e
    # copia o cookie para o cliente do Rust.
    status, _ = python.pede("/api/auth/login", "POST",
                            {"username": usuario, "password": senha})
    if status != 200:
        print(f"login no Python falhou: {status}")
        return 1
    for cookie in python.cookies:
        rust.cookies.set_cookie(cookie)

    caminhos_widgets, ids_semeados = semeia_widgets(python)
    falhou = caminhos_widgets is None
    falhou = falhou or not sucesso_com_itens(python)
    falhou = falhou or not comum_recusado(python, rust, secrets.token_urlsafe(18))
    if not semeia_leituras(python):
        falhou = True
    # Aquece os caches de leitura em segundo plano (uso/SMART dos discos) dos
    # dois lados: a primeira leitura devolve "carregando", a seguinte já traz
    # o valor, e é essa que a comparação confere.
    for cliente in (python, rust):
        cliente.pede("/api/system")
        cliente.pede("/api/system/sensors")
    time.sleep(5)
    if cria_compartilhamento(python, senha):
        falhou = falhou or not compara_dav(args.python, args.rust)
        apaga_compartilhamento(python, senha)
    else:
        print("FALHA criar o compartilhamento WebDAV de teste")
        falhou = True
    for caminho in EXIGIDAS + (caminhos_widgets or []) + ARQUIVOS + args.exigir:
        igual, detalhe = compara(python, rust, caminho)
        if not igual:
            # Serviço externo pode virar a leitura entre as duas chamadas;
            # divergência de verdade repete na segunda.
            time.sleep(5)
            igual, detalhe = compara(python, rust, caminho)
            if igual:
                print(f"ok   {caminho} (na segunda leitura)")
                continue
        print(f"{'ok  ' if igual else 'FALHA'} {caminho}" + ("" if igual else f" — {detalhe}"))
        if not igual and os.environ.get("GITHUB_ACTIONS"):
            # Anotação do CI: a divergência aparece sem abrir o log inteiro.
            print(f"::error title=Paridade HTTP::{caminho} — {detalhe}")
        falhou = falhou or not igual
    for caminho in OBSERVADAS + args.observar:
        igual, detalhe = compara(python, rust, caminho)
        print(f"{'ok  ' if igual else 'obs '} {caminho}" + ("" if igual else f" — {detalhe}"))
    # Sem sessão, os dois fecham igual.
    anon_py, anon_rs = Cliente(args.python), Cliente(args.rust)
    for caminho in EXIGIDAS + ARQUIVOS + ["/api/widgets/places?q=Sao"] + \
            [f"/api/widgets/naoexiste/{rota}" for rota in WIDGET_ROTAS]:
        s_py, _ = anon_py.pede(caminho)
        s_rs, _ = anon_rs.pede(caminho, cabecalhos={"X-VerticeLab-Paridade": "rust"})
        igual = s_py == s_rs == 401
        print(f"{'ok  ' if igual else 'FALHA'} sem sessão {caminho}: {s_py}/{s_rs}")
        falhou = falhou or not igual
    # Limpa o que semeou, pelo Python.
    limpa_leituras(python)
    for widget_id in ids_semeados:
        python.pede(f"/api/widgets/{widget_id}", "DELETE")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
