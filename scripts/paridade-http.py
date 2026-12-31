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
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

# Leitura liberada ou candidata desta etapa: divergência reprova.
EXIGIDAS = [
    # [R5] Leituras de alertas e canais: sem segredo, igual ao Python.
    "/api/alerts/settings",
    "/api/notifications/channels",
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
    # [R5] Histórico: fica observado até o CI provar com linhas de teste.
    "/api/alerts/history",
    "/api/history",
]

# Métricas: o Rust descarrega o que amostrou ao ler; chamando ele primeiro,
# o Python lê o mesmo banco já descarregado e os dois veem a mesma série.
ORDEM_INVERTIDA = ("/api/metrics",)

# [R2] Leituras de widgets: rotas com :id, comparadas com widget semeado.
WIDGET_ROTAS = ["weather", "feed", "minecraft", "calendar", "trello",
                "rates", "uptime-kuma", "github", "vikunja"]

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


def confere_ajustes(python, rust):
    """[R5] PUT /api/alerts/settings pelos dois lados, pelo estado final.

    Muda a espera para outro valor, confere 200 e a mudança real no arquivo,
    e confere também um valor fora da faixa (400 com a mesma mensagem). Depois
    de cada lado, o Python devolve o valor original. Retorna (igual, detalhe).
    """
    caminho = "/api/alerts/settings"
    cab = {"X-VerticeLab-Paridade": "rust"}
    _, texto = python.pede(caminho)
    original = json.loads(texto)["wait_minutes"]
    novo = 4 if original != 4 else 5
    diffs = []

    def lado(cliente, corpo, cabecalhos=None):
        st, txt = cliente.pede(caminho, "PUT", corpo, cabecalhos)
        _, lista = python.pede(caminho)
        estado = json.loads(lista)
        python.pede(caminho, "PUT", {"wait_minutes": original})
        return st, txt, estado

    bom = {"wait_minutes": novo}
    st_py, txt_py, est_py = lado(python, bom)
    st_rs, txt_rs, est_rs = lado(rust, bom, cab)
    if st_py != 200 or st_rs != 200:
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if est_py["wait_minutes"] != novo or est_rs["wait_minutes"] != novo:
        diffs.append("a mudança não chegou ao arquivo")
    if mascara(json.loads(txt_py)) != mascara(json.loads(txt_rs)):
        diffs.append("resposta diferente")
    if est_py != est_rs:
        diffs.append("estado final diferente")

    ruim = {"wait_minutes": 61}
    st_py, txt_py, est_py = lado(python, ruim)
    st_rs, txt_rs, est_rs = lado(rust, ruim, cab)
    if st_py != st_rs:
        diffs.append(f"status fora da faixa {st_py} no Python, {st_rs} no Rust")
    if json.loads(txt_py) != json.loads(txt_rs):
        diffs.append("mensagem fora da faixa diferente")
    if est_py["wait_minutes"] != original or est_rs["wait_minutes"] != original:
        diffs.append("valor inválido mudou o arquivo")
    return not diffs, "; ".join(diffs)


def confere_silencio(python, rust):
    """[R5] PUT /api/alerts/mute pelos dois lados, pelo estado final e pela resposta.

    Silencia um app de teste sem prazo, confere a lista de silenciados nos dois
    lados e desfaz pelo Python. Retorna (igual, detalhe).
    """
    caminho = "/api/alerts/mute"
    cab = {"X-VerticeLab-Paridade": "rust"}
    corpo = {"app": "paridade-silencio", "muted": True, "hours": 0}
    diffs = []

    def lado(cliente, cabecalhos=None):
        st, txt = cliente.pede(caminho, "PUT", corpo, cabecalhos)
        _, lista = python.pede("/api/alerts/settings")
        python.pede(caminho, "PUT", {"app": "paridade-silencio", "muted": False, "hours": 0})
        return st, txt, json.loads(lista)

    st_py, txt_py, est_py = lado(python)
    st_rs, txt_rs, est_rs = lado(rust, cab)
    if st_py != 200 or st_rs != 200:
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if mascara(json.loads(txt_py)) != mascara(json.loads(txt_rs)):
        diffs.append("resposta diferente")
    if est_py.get("muted") != est_rs.get("muted"):
        diffs.append("lista de silenciados diferente")
    if not any(m["app"] == "paridade-silencio" for m in est_py.get("muted", [])):
        diffs.append("o silêncio não entrou no arquivo")
    return not diffs, "; ".join(diffs)


def confere_canal(python, rust):
    """[R5] PUT /api/notifications/channels/{canal} pelos dois lados, pelo estado final.

    Troca o tópico do MQTT (sem conexão externa), confere a visão pública
    depois de cada lado e desfaz pelo Python. Depois confere canal que não
    existe: 400 com a mesma mensagem. Retorna (igual, detalhe).
    """
    caminho = "/api/notifications/channels"
    cab = {"X-VerticeLab-Paridade": "rust"}
    _, texto = python.pede(caminho)
    original = json.loads(texto)["mqtt"]["topic"]
    diffs = []

    def lado(cliente, cabecalhos=None):
        st, txt = cliente.pede(caminho + "/mqtt", "PUT", {"topic": "verticelab/paridade"}, cabecalhos)
        _, lista = python.pede(caminho)
        python.pede(caminho + "/mqtt", "PUT", {"topic": original})
        return st, txt, json.loads(lista)

    st_py, txt_py, est_py = lado(python)
    st_rs, txt_rs, est_rs = lado(rust, cab)
    if st_py != 200 or st_rs != 200:
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if mascara(json.loads(txt_py)) != mascara(json.loads(txt_rs)):
        diffs.append("resposta diferente")
    if est_py != est_rs:
        diffs.append("estado final diferente")
    if est_py["mqtt"]["topic"] != "verticelab/paridade":
        diffs.append("o tópico não mudou no arquivo")
    st_py, txt_py = python.pede(caminho + "/canal-inexistente", "PUT", {})
    st_rs, txt_rs = rust.pede(caminho + "/canal-inexistente", "PUT", {}, cab)
    if (st_py, json.loads(txt_py)) != (st_rs, json.loads(txt_rs)):
        diffs.append(f"canal inexistente: {st_py} no Python, {st_rs} no Rust")
    return not diffs, "; ".join(diffs)


def confere_ntfy(python, rust):
    """[R5] POST /api/notifications/test/ntfy pelos dois lados, contra o ntfy falso do CI.

    Aponta o canal para o ntfy falso com um token de teste, envia pelos dois lados
    e confere o corpo e o cabeçalho Authorization que o falso recebeu. Depois
    um tópico vazio: 400 com a mesma mensagem. Retorna (igual, detalhe).
    """
    falso = "http://127.0.0.1:18080"
    cfg = {"server": "http://verticelab-ntfy-falso:8080", "topic": "paridade", "token": "tk-ci-teste"}
    python.pede("/api/notifications/channels/ntfy", "PUT", cfg)
    diffs = []

    def ultimo():
        with urllib.request.urlopen(falso + "/_ultimo", timeout=10) as r:
            return json.loads(r.read().decode())

    st_py, txt_py = python.pede("/api/notifications/test/ntfy", "POST")
    recebido_py = ultimo()
    st_rs, txt_rs = rust.pede("/api/notifications/test/ntfy", "POST", None,
                              {"X-VerticeLab-Paridade": "rust"})
    recebido_rs = ultimo()
    if (st_py, st_rs) != (200, 200):
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if json.loads(txt_py) != json.loads(txt_rs):
        diffs.append(f"resposta do teste diferente: {txt_py[:200]} x {txt_rs[:200]}")
    if recebido_py != recebido_rs:
        diffs.append("publicação recebida diferente (corpo ou cabeçalho)")
    if recebido_rs["autorizacao"] != "Bearer tk-ci-teste":
        diffs.append(f"cabeçalho de autorização ausente no Rust (resposta Python: {txt_py[:200]}; Rust: {txt_rs[:200]})")

    python.pede("/api/notifications/channels/ntfy", "PUT", {"topic": ""})
    st_py, txt_py = python.pede("/api/notifications/test/ntfy", "POST")
    st_rs, txt_rs = rust.pede("/api/notifications/test/ntfy", "POST", None,
                              {"X-VerticeLab-Paridade": "rust"})
    if (st_py, json.loads(txt_py)) != (st_rs, json.loads(txt_rs)):
        diffs.append(f"tópico vazio: {st_py} no Python, {st_rs} no Rust")
    python.pede("/api/notifications/channels/ntfy", "PUT", {"topic": "paridade"})
    return not diffs, "; ".join(diffs)


def confere_telegram(python, rust):
    """[R5] POST /api/notifications/test/telegram pelos dois lados, contra o falso do CI.

    O Telegram usa VERTICELAB_TELEGRAM_API (no CI, o mesmo falso do ntfy). Confere
    a resposta, o caminho com o token de teste, o corpo e a ausência de cabeçalho
    de autorização. Depois sem token: 400 com a mesma mensagem. Retorna (igual, detalhe).
    """
    cfg = {"bot_token": "123:TESTE-CI", "chat_id": "42"}
    python.pede("/api/notifications/channels/telegram", "PUT", cfg)
    diffs = []

    def ultimo():
        with urllib.request.urlopen("http://127.0.0.1:18080/_ultimo", timeout=10) as r:
            return json.loads(r.read().decode())

    st_py, txt_py = python.pede("/api/notifications/test/telegram", "POST")
    recebido_py = ultimo()
    st_rs, txt_rs = rust.pede("/api/notifications/test/telegram", "POST", None,
                              {"X-VerticeLab-Paridade": "rust"})
    recebido_rs = ultimo()
    if (st_py, st_rs) != (200, 200):
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if json.loads(txt_py) != json.loads(txt_rs):
        diffs.append(f"resposta do teste diferente: {txt_py[:200]} x {txt_rs[:200]}")
    if recebido_py != recebido_rs:
        diffs.append("mensagem recebida diferente (caminho, corpo ou cabeçalho)")
    if recebido_rs["caminho"] != "/bot123:TESTE-CI/sendMessage":
        diffs.append(f"caminho da API do Telegram diferente do esperado (recebido: {recebido_rs['caminho']!r}, resposta: {txt_py[:200]})")

    # Token vazio não apaga o salvo (segredo); o chat_id vazio é que faz faltar a configuração.
    python.pede("/api/notifications/channels/telegram", "PUT", {"chat_id": ""})
    st_py, txt_py = python.pede("/api/notifications/test/telegram", "POST")
    st_rs, txt_rs = rust.pede("/api/notifications/test/telegram", "POST", None,
                              {"X-VerticeLab-Paridade": "rust"})
    if (st_py, json.loads(txt_py)) != (st_rs, json.loads(txt_rs)):
        diffs.append(f"sem token: {st_py} no Python, {st_rs} no Rust")
    return not diffs, "; ".join(diffs)


def confere_mqtt(python, rust):
    """[R5] POST /api/notifications/test/mqtt pelos dois lados, com assinante no broker falso do CI.

    Um mosquitto_sub roda dentro do broker antes de cada envio e devolve a
    primeira mensagem do tópico. Confere resposta, tópico e corpo dos dois
    lados. Depois, broker sem endereço: 400 com a mesma mensagem.
    Retorna (igual, detalhe).
    """
    import subprocess
    cfg = {"host": "verticelab-mqtt-falso", "port": 1883, "topic": "verticelab/paridade", "username": "", "password": ""}
    python.pede("/api/notifications/channels/mqtt", "PUT", cfg)
    diffs = []

    def envia_e_ouve(cliente, cabecalhos=None):
        ouvinte = subprocess.Popen(
            ["docker", "exec", "verticelab-mqtt-falso", "mosquitto_sub", "-h", "localhost",
             "-t", "verticelab/paridade", "-C", "1", "-W", "10"],
            stdout=subprocess.PIPE, text=True)
        time.sleep(1)
        st, txt = cliente.pede("/api/notifications/test/mqtt", "POST", None, cabecalhos)
        recebido, _ = ouvinte.communicate(timeout=20)
        return st, txt, recebido

    st_py, txt_py, rec_py = envia_e_ouve(python)
    st_rs, txt_rs, rec_rs = envia_e_ouve(rust, {"X-VerticeLab-Paridade": "rust"})
    if (st_py, st_rs) != (200, 200):
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if json.loads(txt_py) != json.loads(txt_rs):
        diffs.append(f"resposta do teste diferente: {txt_py[:200]} x {txt_rs[:200]}")
    if rec_py != rec_rs or "Teste de notificação do VerticeLab." not in rec_rs:
        diffs.append(f"mensagem recebida diferente: {rec_py!r} x {rec_rs!r}")

    python.pede("/api/notifications/channels/mqtt", "PUT", {"host": ""})
    st_py, txt_py = python.pede("/api/notifications/test/mqtt", "POST")
    st_rs, txt_rs = rust.pede("/api/notifications/test/mqtt", "POST", None,
                              {"X-VerticeLab-Paridade": "rust"})
    if (st_py, json.loads(txt_py)) != (st_rs, json.loads(txt_rs)):
        diffs.append(f"sem broker: {st_py} no Python, {st_rs} no Rust")
    python.pede("/api/notifications/channels/mqtt", "PUT", {"host": "verticelab-mqtt-falso"})
    return not diffs, "; ".join(diffs)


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
    igual_ajustes, detalhe_ajustes = confere_ajustes(python, rust)
    print(f"{'ok  ' if igual_ajustes else 'FALHA'} PUT /api/alerts/settings" + ("" if igual_ajustes else f" — {detalhe_ajustes}"))
    falhou = falhou or not igual_ajustes
    igual_silencio, detalhe_silencio = confere_silencio(python, rust)
    print(f"{'ok  ' if igual_silencio else 'FALHA'} PUT /api/alerts/mute" + ("" if igual_silencio else f" — {detalhe_silencio}"))
    falhou = falhou or not igual_silencio
    igual_canal, detalhe_canal = confere_canal(python, rust)
    igual_ntfy, detalhe_ntfy = confere_ntfy(python, rust)
    igual_tg, detalhe_tg = confere_telegram(python, rust)
    igual_mq, detalhe_mq = confere_mqtt(python, rust)
    print(f"{'ok  ' if igual_mq else 'FALHA'} POST /api/notifications/test/mqtt" + ("" if igual_mq else f" — {detalhe_mq}"))
    falhou = falhou or not igual_mq
    print(f"{'ok  ' if igual_tg else 'FALHA'} POST /api/notifications/test/telegram" + ("" if igual_tg else f" — {detalhe_tg}"))
    falhou = falhou or not igual_tg
    print(f"{'ok  ' if igual_ntfy else 'FALHA'} POST /api/notifications/test/ntfy" + ("" if igual_ntfy else f" — {detalhe_ntfy}"))
    falhou = falhou or not igual_ntfy
    print(f"{'ok  ' if igual_canal else 'FALHA'} PUT /api/notifications/channels/mqtt" + ("" if igual_canal else f" — {detalhe_canal}"))
    falhou = falhou or not igual_canal
    if not semeia_leituras(python):
        falhou = True
    # Aquece os caches de leitura em segundo plano (uso/SMART dos discos) dos
    # dois lados: a primeira leitura devolve "carregando", a seguinte já traz
    # o valor, e é essa que a comparação confere.
    for cliente in (python, rust):
        cliente.pede("/api/system")
        cliente.pede("/api/system/sensors")
    time.sleep(5)
    for caminho in EXIGIDAS + (caminhos_widgets or []) + args.exigir:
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
    for caminho in EXIGIDAS + ["/api/widgets/places?q=Sao"] + \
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
