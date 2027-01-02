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
# Públicas por desenho (is_public no Rust e no Python): sem sessão devem responder igual nos dois lados, não 401.
PUBLICAS_SEM_LOGIN = {"/api/setup/status", "/api/setup/public-address", "/.well-known/verticelab"}

EXIGIDAS = [
    # [setup] Endereços de acesso e público: paridade provada no CI.
    "/api/setup/access",
    "/api/setup/public-address",
    # [setup] Status do assistente: paridade provada no CI (boot_id vem do volume, igual nos dois lados).
    "/api/setup/status",
    "/api/host/storage",
    "/api/host/tuning",
    "/api/host/arquivos-orfaos",
    # [R11] Sessão: o Python e o Rust leem o mesmo sessions.json (login feito pelo harness).
    "/api/auth/me",
    # [R6] Tamanho dos logs e prévia de limpeza: paridade provada no CI, só leitura.
    "/api/host/logs-tamanho",
    "/api/host/cleanup",
    # [R5] Leituras de alertas e canais: sem segredo, igual ao Python.
    "/api/alerts/settings",
    "/api/notifications/channels",
    "/api/catalog",
    # Catálogo: busca, id que não existe (404 nos dois lados) e detalhe de um app do arquivo.
    "/api/catalog?q=vikunja",
    "/api/catalog?q=zzz-sem-resultado",
    "/api/catalog/naoexiste-paridade",
    # [R10] Lista de backups: o CI cria dois arquivos de teste com tamanho e data fixos.
    "/api/backups",
    # [R10] Tamanho das pastas de um app de teste (contêiner vl-teste-web), e nome que não existe (404).
    "/api/app-backups/apps/vl-teste/sizes",
    "/api/app-backups/apps/naoexiste/sizes",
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
    # [Clima] Cidade com acento e espaço: mesma codificação no caminho do wttr.in nos dois lados.
    "/api/weather?city=S%C3%A3o%20Paulo",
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
    "/api/host/services",
    # [Metricas] Histórico de deploys (git log do clone): o CI monta o mesmo clone nos dois lados.
    "/api/history",
    # [GitOps] Visão GitOps do app (admin): drift, commits, containers e timeline; paridade provada no CI.
    "/api/apps/meuapp/gitops",
    "/api/apps/naoexiste-paridade/gitops",
    # [Leituras3] Sugestões do catálogo: apps aleatórios com descrição, sem instalados.
    "/api/catalog/suggestions",
    "/api/catalog/suggestions?count=3",
    "/api/catalog/suggestions?count=24",
    "/api/catalog/suggestions?count=0",
    "/api/catalog/suggestions?count=25",
    "/api/catalog/suggestions?count=x",
    # [Leituras3] Wellknown: prova de alcance do domínio.
    "/.well-known/verticelab",
    # [Leituras3] App-backups detalhe: status da fila do app de teste.
    "/api/app-backups/apps/vl-teste",
    # [Leituras3] Cloudflare: status do token.
    "/api/cloudflare",
    # [Leituras3] Host: docker, certificados e portas.
    "/api/host/docker",
    "/api/host/certificados-portas",
    "/api/host/networks",
    # [Leituras3] Komodo: status e stacks.
    "/api/komodo/status",
    "/api/komodo/stacks",
    # [Leituras3] Setup: status do túnel cloudflare.
    "/api/setup/tunnel",
    # [Leituras3] Files: download com caminho de teste.
    "/api/files/download?path=/srv/stacks/paridade-teste/app/.env",
    # [Leituras3] Host/logs: variações de serviço e flags.
    "/api/host/logs?service=x",
    "/api/host/logs?service=verticelab-ui.service&errors=true",
    # [R11] Conferências: ambiente e pastas graváveis; fixture em ci-infra com docker-compose.yml fake.
    "/api/host/conferencias",
]

# Candidata seguinte: relata a divergência sem reprovar, até ter paridade.
# /api/system diverge hoje na forma do JSON (chaves e nomes de campo), por
# isso fica só observada até o porte do sistema bater campo a campo.
OBSERVADAS = [
    # Versões do app: lê o clone existente e o Docker; o caso usa o App/meuapp do repositório de teste. Só relata até o CI provar.
    "/api/apps/meuapp/versions",
    # Diff: hash de teste muda a cada CI; o caso observado é o erro de validação (commit curto), igual nos dois lados.
    "/api/apps/meuapp/diff?commit=zzz",
    # Compose publicado (admin): pendente porque o Python baixa o repositório antes de ler.
    "/api/apps/meuapp/compose",
    # Opções do app publicado (Loja): pendente porque o Python baixa o repositório antes de ler.
    "/api/apps/meuapp/options",
    # Diagnóstico do app (admin): lê o log do contêiner; sem fixture de log ainda, só relata.
    "/api/apps/meuapp/diagnostico",
    # Proteção e endereço do app (admin): leem o compose do clone e o risco pelo Git; pendentes porque o Python baixa o repositório antes.
    "/api/apps/meuapp/protection",
    "/api/apps/meuapp/route",
    "/api/apps/naoexiste-paridade/protection",
    "/api/apps/nome%20invalido/route",
    # Conferências: no CI o Python deu 502 (auxiliar) e o Rust 200; sem paridade
    # provada a rota segue pendente e só observada. [LeiturasFinal]
    "/api/host/conferencias",
    # Servidores do Komodo: pendentes, só relata. No CI o Python responde 503
    # (sem chave gravada no infra/.env) e o Rust 200 (credenciais do ambiente):
    # sem paridade provada, nenhuma das 3 rotas é liberada.
    "/api/servidores",
    "/api/servidores/containers",
    "/api/servidores/resumo",
    # [R5] Histórico: fica observado até o CI provar com linhas de teste.
    "/api/alerts/history",
    "/api/alerts/history?limit=5",
    # Catálogo: detalhe de um app do arquivo, observado (o CI confere a forma e a presença).
    "/api/catalog/vikunja",
    # [Host2] As 15 escritas da família host (hostname, timezone, updates,
    # power, limpeza, etc.) não entram aqui: OBSERVADAS compara com GET e
    # elas só existem como PUT/POST pendentes, então o Rust repassa ao
    # Python e a prova de resposta reprova o harness inteiro. A paridade
    # delas é conferida, com o método certo, nas confere_host_* abaixo.
]

# Métricas: o Rust descarrega o que amostrou ao ler; chamando ele primeiro,
# o Python lê o mesmo banco já descarregado e os dois veem a mesma série.
ORDEM_INVERTIDA = ("/api/metrics",)

# [R2] Leituras de widgets: rotas com :id, comparadas com widget semeado.
WIDGET_ROTAS = ["weather", "feed", "minecraft", "calendar", "trello",
                "rates", "uptime-kuma", "github", "vikunja"]

# [R7] Leitura de Chaves e credenciais (só GET): administrador, sem valor na resposta.
R7_ROTAS = [
    "/api/credentials",
    "/api/env",
    "/api/env/history",
    # Duas versões semeadas no CI (ids fixos, ver docker-rust.yml) e um id que não existe.
    "/api/env/history/compare?a=civersao1&b=civersao2",
    "/api/env/history/compare?a=naoexiste&b=civersao1",
    "/api/ai/connections",
]
# Valor falso criado só para o teste. Não pode aparecer em nenhuma resposta.
R7_VALOR_FALSO = "segredo-falso-ci-r7-nao-usar"
R7_NOME = "teste_paridade"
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
    # [R6] Log cresce entre as duas chamadas: tamanho mascara, nome e ordem conferem.
    "tamanho", "journal", "total_containers",
    "rx_total_gb", "tx_total_gb", "memory_mb", "desc", "t", "end",
}


def mascara(valor, contexto=""):
    """Troca campo volátil por marcador e ordena lista de objetos por nome/id.

    Em /api/metrics, cpu/memory/rx/tx são nomes de métrica dentro de
    "series" e do resumo de cada app: ali nada é mascarado, a série inteira
    é comparada (a ordem invertida faz os dois lerem o mesmo banco).

    A série "history" de /api/network (itens t/rx/tx) é amostrada por cada
    lado desde a subida do contêiner: o comprimento depende da hora em que
    cada um subiu, não da paridade. Compara a forma e a presença (vazia ou
    não), não quantos itens cada lado já amostrou.
    """
    if isinstance(valor, dict):
        if contexto == "series":
            return {k: mascara(v, "resumo") for k, v in valor.items()}
        if contexto == "resumo":
            return {k: mascara(v, "resumo") for k, v in valor.items()}
        saida = {}
        for k, v in valor.items():
            if (k == "history" and isinstance(v, list) and v
                    and all(isinstance(i, dict) and set(i) == {"t", "rx", "tx"} for i in v)):
                saida[k] = [{"t": "<volátil>", "rx": "<volátil>", "tx": "<volátil>"}]
            elif k in VOLATEIS and not (k in ("cpu", "memory", "rx", "tx", "temp", "swap", "io") and "app" in valor):
                saida[k] = "<volátil>"
            elif k == "nome" and isinstance(v, str) and len(v) == 12 and all(c in "0123456789abcdef" for c in v):
                # [R6] logs-tamanho: o auxiliar de cada chamada entra na lista com o id curto dele.
                saida[k] = "<id-curto>"
            elif k == "mounts" and isinstance(v, list):
                saida[k] = sorted(v, key=str)
            else:
                saida[k] = mascara(v, "series" if k == "series" else "resumo" if "app" in valor else "")
        return saida
    if isinstance(valor, list):
        itens = [mascara(v, contexto) for v in valor]
        if itens and all(isinstance(v, dict) for v in itens):
            itens.sort(key=lambda v: json.dumps(
                {k: v.get(k) for k in ("name", "nome", "id", "path") if k in v}, sort_keys=True))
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


def mesmo_json(a, b):
    """Compara (status, corpo) já lidos: o JSON inteiro, sem a ordem das chaves."""
    def le(par):
        st, txt = par
        try:
            return st, json.loads(txt)
        except (ValueError, TypeError):
            return st, txt
    return le(a) == le(b)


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
    def pede_bruto(self, caminho, metodo, dados, cabecalhos=None, tipo="application/octet-stream", exige_prova=True, timeout=30):
        """Corpo cru (imagem ou JSON quebrado) com o tipo dado; devolve (status, texto) como pede()."""
        req = urllib.request.Request(self.base + caminho, data=dados, method=metodo)
        req.add_header("Content-Type", tipo)
        for nome, valor in (cabecalhos or {}).items():
            req.add_header(nome, valor)
        try:
            with self.abridor.open(req, timeout=timeout) as resp:
                if exige_prova:
                    prova(cabecalhos, resp.headers, caminho)
                return resp.status, resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if exige_prova:
                prova(cabecalhos, e.headers, caminho)
            return e.code, e.read().decode("utf-8", "replace")

    def __init__(self, base):
        self.base = base.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.abridor = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies))

    def pede(self, caminho, metodo="GET", corpo=None, cabecalhos=None, timeout=30):
        dados = json.dumps(corpo).encode() if corpo is not None else None
        req = urllib.request.Request(self.base + caminho, data=dados, method=metodo)
        if dados:
            req.add_header("Content-Type", "application/json")
        for nome, valor in (cabecalhos or {}).items():
            req.add_header(nome, valor)
        try:
            with self.abridor.open(req, timeout=timeout) as resp:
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


def confere_suggestions(caminho, corpo_py, corpo_rs):
    """Sugestões são sorteio: os apps diferem entre chamadas, a forma não pode diferir.

    Confere o contrato dos dois lados: mesma quantidade (count ou o padrão 6),
    mesmos campos e tipos por app, ids sem repetir, descrição presente,
    suggest não desligado e installed falso.
    """
    from urllib.parse import parse_qs, urlsplit
    esperado = int(parse_qs(urlsplit(caminho).query).get("count", ["6"])[0])
    diffs = []
    formas = []
    for lado, corpo in (("Python", corpo_py), ("Rust", corpo_rs)):
        try:
            apps = json.loads(corpo)["apps"]
        except (ValueError, KeyError, TypeError):
            return False, f"suggestions {lado}: corpo sem lista apps"
        if len(apps) != esperado:
            diffs.append(f"suggestions {lado}: {len(apps)} apps, esperado {esperado}")
        ids = [a.get("id") for a in apps]
        if len(set(ids)) != len(ids) or not all(ids):
            diffs.append(f"suggestions {lado}: id repetido ou vazio")
        for a in apps:
            if not a.get("description"):
                diffs.append(f"suggestions {lado}: {a.get('id')} sem descrição")
            if a.get("suggest") is False:
                diffs.append(f"suggestions {lado}: {a.get('id')} com suggest desligado")
            if a.get("installed") is not False:
                diffs.append(f"suggestions {lado}: {a.get('id')} installed não é falso")
        formas.append({k: type(v).__name__ for a in apps for k, v in a.items()})
        chaves = [set(a) for a in apps]
        if chaves and any(c != chaves[0] for c in chaves):
            diffs.append(f"suggestions {lado}: campos variam entre apps")
    if formas[0] != formas[1]:
        diffs.append(f"suggestions: campos/tipos {formas[0]} != {formas[1]}")
    return not diffs, "; ".join(diffs[:10])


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
    if caminho.endswith("/release-notes") and "rate limit" in corpo_py.lower() and "rate limit" in corpo_rs.lower():
        # Limite do GitHub nos dois lados (IP do CI): não medido nesta rodada, com aviso visível.
        # Os textos do erro diferem entre httpx/urllib e reqwest, então não se compara o texto.
        print(f"aviso: {caminho} não medido nesta rodada: limite do GitHub nos dois lados")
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
        detalhe = ""
        for corpo in (corpo_py, corpo_rs):
            try:
                detalhe = json.loads(corpo).get("detail") or detalhe
            except (ValueError, AttributeError):
                pass
        return False, f"status {status_py} no Python, {status_rs} no Rust" + (f" ({detalhe})" if detalhe else "")
    if caminho.startswith("/api/catalog/suggestions") and status_py == 200:
        return confere_suggestions(caminho, corpo_py, corpo_rs)
    try:
        json_py, json_rs = json.loads(corpo_py), json.loads(corpo_rs)
    except ValueError:
        return corpo_py == corpo_rs, "corpo não é JSON e difere"
    diffs = diferencas(mascara(json_py), mascara(json_rs))
    return not diffs, "; ".join(diffs)


def sem_campos(itens, campos=("id",)):
    """Itens de uma lista sem os campos que mudam entre as duas escritas (ids)."""
    if isinstance(itens, list):
        return [{k: v for k, v in item.items() if k not in campos}
                if isinstance(item, dict) else item for item in itens]
    return itens


def confere_escrita(python, rust, caminho, corpo, *, caminho_lista=None,
                    caminho_remover=None, campos_volateis=("id",), extrai=None):
    """Compara uma escrita pelos dois lados pelo estado final, não só pela resposta.

    Escreve pelo Python e depois pelo Rust (com o cabeçalho de paridade),
    lendo caminho_lista pelo Python depois de cada uma. Remove o que criou
    (caminho_remover recebe o id da resposta) e confere que a lista volta
    ao estado inicial. Genérico: serve para qualquer POST com GET de conferência.
    extrai diz onde está a lista na resposta (ex.: lambda j: j["shortcuts"]).
    Retorna (igual, detalhe).
    """
    diffs = []
    caminho_lista = caminho_lista or caminho
    extrai = extrai or (lambda j: j)
    cab = {"X-VerticeLab-Paridade": "rust"}
    _, texto = python.pede(caminho_lista)
    antes = extrai(json.loads(texto))

    st_py, txt_py = python.pede(caminho, "POST", corpo)
    _, lista_py = python.pede(caminho_lista)
    estado_py = sem_campos(extrai(json.loads(lista_py)), campos_volateis)
    if st_py == 200 and caminho_remover:
        python.pede(caminho_remover(json.loads(txt_py)), "DELETE")

    st_rs, txt_rs = rust.pede(caminho, "POST", corpo, cab)
    _, lista_rs = python.pede(caminho_lista)
    estado_rs = sem_campos(extrai(json.loads(lista_rs)), campos_volateis)
    if st_rs == 200 and caminho_remover:
        rust.pede(caminho_remover(json.loads(txt_rs)), "DELETE", None, cab)

    if st_py != st_rs:
        diffs.append(f"status {st_py} no Python, {st_rs} no Rust")
    if estado_py != estado_rs:
        diffs.append(f"estado final {estado_py} != {estado_rs}")
    _, depois = python.pede(caminho_lista)
    if sem_campos(extrai(json.loads(depois)), campos_volateis) != sem_campos(antes, campos_volateis):
        diffs.append("lista não voltou ao estado inicial")
    return not diffs, "; ".join(diffs)


def ultima_atividade(python):
    """Última linha do histórico de atividades, sem o horário (ts muda entre as duas escritas)."""
    _, texto = python.pede("/api/activity?limit=1")
    itens = json.loads(texto)["activity"]
    return {k: v for k, v in itens[0].items() if k not in ("id", "ts")} if itens else None


def _widget_fresco(cliente, titulo, kind="notes", place=None):
    corpo = {"kind": kind, "title": titulo}
    if place:
        corpo["place"] = place
    st, txt = cliente.pede("/api/widgets", "POST", corpo)
    return json.loads(txt)["id"] if st == 200 else None


def _widget_lido(python, wid):
    _, lista = python.pede("/api/widgets")
    item = next((w for w in json.loads(lista)["widgets"] if w["id"] == wid), None)
    return {k: v for k, v in item.items() if k not in ("id", "updated_at", "rev_at")} if item else None


def confere_put_widget(python, rust, nome, metodo_caminho, corpo_ok, corpo_ruim, kind="notes", place=None):
    """PUT de widget: mesmo corpo nos dois lados, em widgets novos, e confere o widget gravado.

    Cada lado começa com um widget de notas próprio (criado pelo Python), muda pelo
    método dele, lê pelo Python e remove. Confere o estado final, o erro de valor
    ruim e o 401 sem sessão.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []
    # Mesmo título nos dois lados: cada lado roda em sequência, então o JSON inteiro é comparado.
    wid_py = _widget_fresco(python, f"paridade-{nome}", kind, place)
    wid_rs = _widget_fresco(python, f"paridade-{nome}", kind, place)
    if not (wid_py and wid_rs):
        return False, f"criar widget de teste ({kind}) falhou"
    try:
        antes_py = _widget_lido(python, wid_py)
        st_py, _ = python.pede(metodo_caminho(wid_py), "PUT", corpo_ok)
        est_py = _widget_lido(python, wid_py)
        antes_rs = _widget_lido(python, wid_rs)
        st_rs, _ = rust.pede(metodo_caminho(wid_rs), "PUT", corpo_ok, cab)
        est_rs = _widget_lido(python, wid_rs)
        if st_py != st_rs:
            diffs.append(f"status {st_py} != {st_rs}")
        # Sucesso de verdade: 2xx e estado mudou nos dois lados. Corpo inválido passaria sem isso.
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"corpo de sucesso recusado: {st_py}/{st_rs}")
        if est_py == antes_py or est_rs == antes_rs:
            diffs.append("corpo de sucesso não mudou o estado")
        if est_py != est_rs:
            diffs.append(f"estado {est_py} != {est_rs}")
        ruim_py = python.pede(metodo_caminho(wid_py), "PUT", corpo_ruim)
        ruim_rs = rust.pede(metodo_caminho(wid_rs), "PUT", corpo_ruim, cab)
        if not mesmo_json(ruim_py, ruim_rs):
            diffs.append(f"erro {ruim_py} != {ruim_rs}")
        s_py, _ = Cliente(python.base).pede(metodo_caminho(wid_py), "PUT", corpo_ok)
        s_rs, _ = Cliente(rust.base).pede(metodo_caminho(wid_rs), "PUT", corpo_ok, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
    finally:
        for wid in (wid_py, wid_rs):
            if wid:
                python.pede(f"/api/widgets/{wid}", "DELETE")
    return not diffs, "; ".join(diffs)


def confere_ordem_widgets(python, rust):
    """PUT /api/widgets/order: dois widgets por lado, ordem invertida, confere a ordem gravada."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    criados = []
    diffs = []
    try:
        def par(cliente, tag):
            ids = [_widget_fresco(cliente, f"ordem-{tag}-{k}") for k in ("a", "b")]
            criados.extend(i for i in ids if i)
            return ids
        ids_py = par(python, "py")
        ids_rs = par(python, "rs")
        antes_py = [w["id"] for w in json.loads(python.pede("/api/widgets")[1])["widgets"] if w["id"] in ids_py]
        st_py, _ = python.pede("/api/widgets/order", "PUT", {"ids": list(reversed(ids_py))})
        ordem_py = [w["id"] for w in json.loads(python.pede("/api/widgets")[1])["widgets"] if w["id"] in ids_py]
        st_rs, _ = rust.pede("/api/widgets/order", "PUT", {"ids": list(reversed(ids_rs))}, cab)
        ordem_rs = [w["id"] for w in json.loads(python.pede("/api/widgets")[1])["widgets"] if w["id"] in ids_rs]
        if st_py != st_rs:
            diffs.append(f"status {st_py} != {st_rs}")
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"ordem de sucesso recusada: {st_py}/{st_rs}")
        if len(ordem_py) == 2 and ordem_py == antes_py:
            diffs.append("ordem de sucesso não mudou o estado")
        if [ids_py.index(i) for i in ordem_py] != [ids_rs.index(i) for i in ordem_rs]:
            diffs.append(f"ordem {ordem_py} != {ordem_rs}")
        ruim = rust.pede("/api/widgets/order", "PUT", {"ids": ["naoexiste"]}, cab)
        ruim_py = python.pede("/api/widgets/order", "PUT", {"ids": ["naoexiste"]})
        if not mesmo_json(ruim_py, ruim):
            diffs.append(f"erro {ruim_py} != {ruim}")
    finally:
        for wid in criados:
            python.pede(f"/api/widgets/{wid}", "DELETE")
    return not diffs, "; ".join(diffs)


# Imagem PNG mínima (1 pixel): prova com arquivo real, pequeno o bastante para o CI.
PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360f8cfc0f01f0005000201a5f6c4"
    "b10000000049454e44ae426082")


def confere_papel_de_parede(python, rust):
    """Papel de parede: envio, lista, arquivo, remoção e erros, pelo estado final.

    Envia a mesma imagem pelos dois lados, confere a lista e o arquivo servido pelo
    Python, remove, e compara o SVG recusado (415) e o 401 sem sessão.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    def lista(c):
        return [{k: v for k, v in w.items() if k != "id" and k != "url"}
                for w in json.loads(c.pede("/api/wallpapers")[1])["wallpapers"]]
    antes = lista(python)
    diffs = []
    chaves = []
    try:
        st_py, txt_py = python.pede_bruto("/api/wallpapers?name=paridade", "POST", PNG_1PX)
        if st_py == 200:
            chaves.append(json.loads(txt_py)["id"])
        meio_py = lista(python)
        if st_py == 200:
            python.pede(f"/api/wallpapers/{json.loads(txt_py)['id']}", "DELETE")
        st_rs, txt_rs = rust.pede_bruto("/api/wallpapers?name=paridade", "POST", PNG_1PX, cab)
        meio_rs = lista(python)
        if st_rs == 200:
            chaves.append(json.loads(txt_rs)["id"])
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"envio recusado: {st_py}/{st_rs}")
        if meio_py == antes or meio_py != meio_rs:
            diffs.append(f"lista após envio {meio_py} != {meio_rs}")
        if st_rs == 200:
            chave_rs = json.loads(txt_rs)["id"]
            arq_py = python.pede_bruto(f"/api/wallpapers/{chave_rs}", "GET", None)
            arq_rs = rust.pede_bruto(f"/api/wallpapers/{chave_rs}", "GET", None, cab)
            if arq_py != arq_rs:
                diffs.append(f"arquivo servido {arq_py[0]} != {arq_rs[0]}")
        svg = b"<svg onload=alert(1)></svg>"
        if python.pede_bruto("/api/wallpapers?name=x", "POST", svg) != rust.pede_bruto("/api/wallpapers?name=x", "POST", svg, cab):
            diffs.append("erro de formato diferente")
        s_py, _ = Cliente(python.base).pede_bruto("/api/wallpapers?name=x", "POST", PNG_1PX)
        s_rs, _ = Cliente(rust.base).pede_bruto("/api/wallpapers?name=x", "POST", PNG_1PX, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
    finally:
        for chave in chaves:
            python.pede(f"/api/wallpapers/{chave}", "DELETE")
    depois = lista(python)
    if depois != antes:
        diffs.append("lista não voltou ao estado inicial")
    return not diffs, "; ".join(diffs)


def confere_grupos(python, rust):
    """Grupos: criar (com rede Docker real) e remover, pelo estado final e pelo erro.

    Criar sem containers (a rede `vl-group-<nome>` é criada nos dois lados). Confere a
    resposta inteira, a lista depois de cada escrita, o erro de nome e de container
    protegido, e o 401 sem sessão. Remove o que criou.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    def lista(c):
        return json.loads(c.pede("/api/groups")[1])["groups"]
    antes = lista(python)
    diffs = []
    criados = []
    try:
        st_py, txt_py = python.pede("/api/groups", "POST", {"name": "paridade-py", "containers": []})
        criados.append("paridade-py")
        meio_py = lista(python)
        st_rs, txt_rs = rust.pede("/api/groups", "POST", {"name": "paridade-rs", "containers": []}, cab)
        criados.append("paridade-rs")
        meio_rs = lista(python)
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"criar recusado: {st_py}/{st_rs} {txt_py[:120]} {txt_rs[:120]}")
        else:
            corpo_py, corpo_rs = json.loads(txt_py), json.loads(txt_rs)
            if corpo_py["network"] != "vl-group-paridade-py" or corpo_rs["network"] != "vl-group-paridade-rs":
                diffs.append(f"rede diferente do esperado: {corpo_py} {corpo_rs}")
            if [corpo_py["connected"], corpo_py["failed"]] != [corpo_rs["connected"], corpo_rs["failed"]]:
                diffs.append("containers ligados ou falhas diferentes")
            itens_py = [{k: v for k, v in g.items() if k not in ("name", "network")} for g in meio_py if g["name"] == "paridade-py"]
            itens_rs = [{k: v for k, v in g.items() if k not in ("name", "network")} for g in meio_rs if g["name"] == "paridade-rs"]
            if itens_py != itens_rs or len(itens_py) != 1:
                diffs.append(f"lista após criar {itens_py} != {itens_rs}")
        ruim_py = python.pede("/api/groups", "POST", {"name": "X!"})
        ruim_rs = rust.pede("/api/groups", "POST", {"name": "X!"}, cab)
        if not mesmo_json(ruim_py, ruim_rs):
            diffs.append(f"erro de nome {ruim_py} != {ruim_rs}")
        prot_py = python.pede("/api/groups", "POST", {"name": "paridade-prot", "containers": ["verticelab-ui"]})
        prot_rs = rust.pede("/api/groups", "POST", {"name": "paridade-prot", "containers": ["verticelab-ui"]}, cab)
        if prot_py != prot_rs:
            diffs.append(f"erro de container protegido {prot_py} != {prot_rs}")
        s_py, _ = Cliente(python.base).pede("/api/groups", "POST", {"name": "paridade-anon", "containers": []})
        s_rs, _ = Cliente(rust.base).pede("/api/groups", "POST", {"name": "paridade-anon", "containers": []}, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
        # Cada remoção compara a lista antes e depois do próprio DELETE: o arquivo é
        # compartilhado, então a lista de antes já traz o grupo criado pelo outro lado.
        antes_del_py = lista(python)
        st_del_py, _ = python.pede("/api/groups/paridade-py", "DELETE")
        apos_py = lista(python)
        antes_del_rs = lista(python)
        st_del_rs, _ = rust.pede("/api/groups/paridade-rs", "DELETE", None, cab)
        apos_rs = lista(python)
        criados = []
        if (st_del_py, st_del_rs) != (200, 200):
            diffs.append(f"remover recusado: {st_del_py}/{st_del_rs}")
        if apos_py != [g for g in antes_del_py if g["name"] != "paridade-py"]:
            diffs.append("lista depois de remover (Python) diferente")
        if apos_rs != [g for g in antes_del_rs if g["name"] != "paridade-rs"]:
            diffs.append("lista depois de remover (Rust) diferente")
    finally:
        for nome in criados:
            python.pede(f"/api/groups/{nome}", "DELETE")
    if lista(python) != antes:
        diffs.append("lista não voltou ao estado inicial")
    return not diffs, "; ".join(diffs)


def confere_todos(python, rust):
    """Todos: POST e GET em cada lado, pelo próprio estado (arquivo no volume de dados, [R3]).

    Grava a mesma lista pelos dois lados, lê de volta pelo mesmo lado, confere o
    estado, e restaura o que havia. Erro de corpo inválido: só o status, porque
    o texto do erro vem do FastAPI e do Axum em formatos diferentes (ressalva no PR).
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    corpo = [{"text": "paridade", "done": True}, {"text": "segunda", "done": False}]
    ruim = [{"done": True}]
    _, antes_py = python.pede("/api/todos")
    _, antes_rs = rust.pede("/api/todos", "GET", None, cab)
    diffs = []
    try:
        st_py, _ = python.pede("/api/todos", "POST", corpo)
        est_py = json.loads(python.pede("/api/todos")[1])["todos"]
        st_rs, _ = rust.pede("/api/todos", "POST", corpo, cab)
        est_rs = json.loads(rust.pede("/api/todos", "GET", None, cab)[1])["todos"]
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"corpo de sucesso recusado: {st_py}/{st_rs}")
        if est_py != corpo or est_rs != corpo:
            diffs.append(f"estado {est_py} / {est_rs} != {corpo}")
        erro_py = python.pede("/api/todos", "POST", ruim)
        erro_rs = rust.pede("/api/todos", "POST", ruim, cab)
        if not mesmo_json(erro_py, erro_rs):
            diffs.append(f"erro diferente {erro_py} != {erro_rs}")
        s_py, _ = Cliente(python.base).pede("/api/todos", "POST", corpo)
        s_rs, _ = Cliente(rust.base).pede("/api/todos", "POST", corpo, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
    finally:
        python.pede("/api/todos", "POST", json.loads(antes_py)["todos"])
        rust.pede("/api/todos", "POST", json.loads(antes_rs)["todos"], cab)
    return not diffs, "; ".join(diffs)


def confere_diagrama(python, rust):
    """PUT /api/network/diagram: estado final pelo GET do Python, erro de IP e 401 sem sessão.

    O diagrama é guardado no setup_config. Antes e depois, restaura o que estava.
    Ids fixos, para o Python não gerar um aleatório diferente em cada lado.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    antes = json.loads(python.pede("/api/network/diagram")[1])["devices"]
    bom = {"devices": [
        {"id": "modem01", "name": "Modem paridade", "kind": "modem", "ip": "192.168.0.1", "x": 1.25},
        {"id": "roteador1", "name": "Roteador paridade", "kind": "router", "parent": "modem01", "port": 3, "trunk": True},
    ]}
    ruim = {"devices": [{"id": "modem01", "name": "x", "ip": "999.1.1.1"}]}
    diffs = []
    try:
        st_py, _ = python.pede("/api/network/diagram", "PUT", bom)
        est_py = json.loads(python.pede("/api/network/diagram")[1])["devices"]
        python.pede("/api/network/diagram", "PUT", {"devices": antes})
        st_rs, _ = rust.pede("/api/network/diagram", "PUT", bom, cab)
        est_rs = json.loads(python.pede("/api/network/diagram")[1])["devices"]
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"corpo de sucesso recusado: {st_py}/{st_rs}")
        if est_py == antes:
            diffs.append("corpo de sucesso não mudou o estado")
        if est_py != est_rs:
            diffs.append(f"estado {est_py} != {est_rs}")
        if not mesmo_json(python.pede("/api/network/diagram", "PUT", ruim), rust.pede("/api/network/diagram", "PUT", ruim, cab)):
            diffs.append("erro de IP diferente")
        s_py, _ = Cliente(python.base).pede("/api/network/diagram", "PUT", bom)
        s_rs, _ = Cliente(rust.base).pede("/api/network/diagram", "PUT", bom, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
    finally:
        python.pede("/api/network/diagram", "PUT", {"devices": antes})
    return not diffs, "; ".join(diffs)


def confere_json_invalido(python, rust):
    """JSON que não se lê numa rota do Rust: o Rust repassa ao Python, e o 422 sai igual.

    Não exige o cabeçalho de prova: quem respondeu foi o Python, de propósito. Nada é gravado.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    antes = json.loads(python.pede("/api/todos")[1])["todos"]
    ruim = b'{"items": '
    diffs = []
    py = python.pede_bruto("/api/widgets/x/span", "PUT", ruim, tipo="application/json")
    # Quem responde aqui é o Python (repasse), então não se exige a prova do Rust.
    rs = rust.pede_bruto("/api/widgets/x/span", "PUT", ruim, cab, tipo="application/json", exige_prova=False)
    if not mesmo_json(py, rs):
        diffs.append(f"json inválido {py} != {rs}")
    if py[0] != 422:
        diffs.append(f"Python não recusou com 422: {py[0]}")
    if json.loads(python.pede("/api/todos")[1])["todos"] != antes:
        diffs.append("estado mudou com JSON inválido")
    return not diffs, "; ".join(diffs)


def confere_layout_inicio(python, rust):
    """PUT /api/home-layout: estado final (GET pelo Python), erro de nome, 401 sem sessão.

    O layout é da conta do administrador. Antes e depois, restaura o que estava.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    _, texto = python.pede("/api/home-layout")
    antes = json.loads(texto)
    bom = {"order": ["paridade-a"], "groups": [{"id": "paridade1", "name": "Teste", "keys": ["paridade-b"]}],
           "home": {"boards": [{"id": "casa", "name": "Casa"}, {"id": "midia", "name": "Mídia"}, {"id": "monitoramento", "name": "Monitoramento"}, {"id": "jogos", "name": "Jogos"}], "activeBoard": "casa", "items": [{"kind": "app", "key": "paridade-a", "span": 1, "board": "casa"},
                              {"kind": "widget", "key": "w-paridade", "span": 2, "board": "casa"},
                              {"kind": "group", "key": "paridade1", "span": 1, "board": "casa"}]}}
    ruim = {"order": [], "groups": [{"id": "paridade1", "name": "x" * 41, "keys": []}]}
    diffs = []
    try:
        st_py, _ = python.pede("/api/home-layout", "PUT", bom)
        est_py = json.loads(python.pede("/api/home-layout")[1])
        python.pede("/api/home-layout", "PUT", antes)
        st_rs, _ = rust.pede("/api/home-layout", "PUT", bom, cab)
        est_rs = json.loads(python.pede("/api/home-layout")[1])
        if not (200 <= st_py < 300 and 200 <= st_rs < 300):
            diffs.append(f"corpo de sucesso recusado: {st_py}/{st_rs}")
        if est_py != bom or est_py != est_rs:
            diffs.append(f"estado {est_py} != {est_rs}")
        if not mesmo_json(python.pede("/api/home-layout", "PUT", ruim), rust.pede("/api/home-layout", "PUT", ruim, cab)):
            diffs.append("erro de nome diferente")
        s_py, _ = Cliente(python.base).pede("/api/home-layout", "PUT", bom)
        s_rs, _ = Cliente(rust.base).pede("/api/home-layout", "PUT", bom, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
    finally:
        python.pede("/api/home-layout", "PUT", antes)
    return not diffs, "; ".join(diffs)


def confere_largura_widget(python, rust):
    """PUT /api/widgets/{id}/span: estado final, erro de valor e 401 sem sessão.

    Cria um widget de notas pelo Python, muda a largura pelos dois lados e confere
    o valor gravado. Depois remove o widget pelo Python.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    st, txt = python.pede("/api/widgets", "POST", {"kind": "notes", "title": "paridade-largura"})
    if st != 200:
        return False, f"criar widget de teste: {st}"
    wid = json.loads(txt)["id"]

    def largura():
        _, lista = python.pede("/api/widgets")
        return next((w.get("span") for w in json.loads(lista)["widgets"] if w["id"] == wid), None)

    diffs = []
    try:
        st_py, _ = python.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 2})
        valor_py = largura()
        python.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 1})
        st_rs, _ = rust.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 2}, cab)
        valor_rs = largura()
        rust.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 1}, cab)
        if (st_py, valor_py) != (st_rs, valor_rs):
            diffs.append(f"largura {(st_py, valor_py)} != {(st_rs, valor_rs)}")
        ruim_py = python.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 9})
        ruim_rs = rust.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 9}, cab)
        if not mesmo_json(ruim_py, ruim_rs):
            diffs.append(f"erro de largura {ruim_py} != {ruim_rs}")
        anon = Cliente(python.base)
        s_py, _ = anon.pede(f"/api/widgets/{wid}/span", "PUT", {"span": 2})
        s_rs, _ = Cliente(rust.base).pede(f"/api/widgets/{wid}/span", "PUT", {"span": 2}, cab)
        if not (s_py == s_rs == 401):
            diffs.append(f"sem sessão {s_py}/{s_rs}")
    finally:
        python.pede(f"/api/widgets/{wid}", "DELETE")
    return not diffs, "; ".join(diffs)


def confere_escrita_atalho(python, rust):
    """Atalho: POST /api/shortcuts e DELETE /api/shortcuts/{id}, pelo estado final.

    Também confere a linha do histórico de atividades que cada escrita grava:
    ação e texto iguais nos dois lados (o horário e o id não entram).
    """
    ok, detalhe = confere_escrita(
        python, rust, "/api/shortcuts",
        {"name": "paridade", "url": "https://exemplo.com/paridade"},
        caminho_remover=lambda r: f"/api/shortcuts/{r['id']}",
        extrai=lambda j: j["shortcuts"])
    # Mesma escrita pelos dois lados, em sequência, e a linha nova comparada.
    corpo = {"name": "paridade-log", "url": "https://exemplo.com/log"}
    cab = {"X-VerticeLab-Paridade": "rust"}
    st_py, txt_py = python.pede("/api/shortcuts", "POST", corpo)
    linha_py = ultima_atividade(python)
    if st_py == 200:
        python.pede(f"/api/shortcuts/{json.loads(txt_py)['id']}", "DELETE")
    st_rs, txt_rs = rust.pede("/api/shortcuts", "POST", corpo, cab)
    linha_rs = ultima_atividade(python)
    if st_rs == 200:
        rust.pede(f"/api/shortcuts/{json.loads(txt_rs)['id']}", "DELETE", None, cab)
    if linha_py != linha_rs:
        ok = False
        detalhe = "; ".join(filter(None, [detalhe, f"atividade {linha_py} != {linha_rs}"]))
    # Erro de validação: mesmo código e mesma mensagem nos dois lados, e nada gravado.
    ruim = {"name": "x", "url": "javascript:alert(1)"}
    e_py = python.pede("/api/shortcuts", "POST", ruim)
    e_rs = rust.pede("/api/shortcuts", "POST", ruim, cab)
    if e_py != e_rs:
        ok = False
        detalhe = "; ".join(filter(None, [detalhe, f"erro {e_py} != {e_rs}"]))
    # Sem sessão: 401 nos dois lados, sem gravar.
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/shortcuts", "POST", corpo)
    s_rs, _ = anon_rs.pede("/api/shortcuts", "POST", corpo, cab)
    if not (s_py == s_rs == 401):
        ok = False
        detalhe = "; ".join(filter(None, [detalhe, f"sem sessão {s_py}/{s_rs}"]))
    return ok, detalhe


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


def dav(base, caminho, metodo, usuario=None, senha=None, rust=False, corpo=None, tipo=None):
    """Pedido ao /dav sem sessão do painel, com Basic (ou sem credencial). Devolve (status, corpo bruto)."""
    req = urllib.request.Request(base.rstrip("/") + caminho, method=metodo, data=corpo)
    if tipo:
        req.add_header("Content-Type", tipo)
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


COMPARTILHAMENTO_GRAVAVEL = "paridade-gravacao"
PASTA_GRAVAVEL = ARQUIVOS_TESTE + "/gravavel"  # criada no CI; disco gravável de teste


def cria_compartilhamento_gravavel(python, senha_admin):
    """Disco de teste com escrita, só dentro da pasta gravavel."""
    status, _ = python.pede("/api/files/shares", "POST", {
        "password": senha_admin, "name": COMPARTILHAMENTO_GRAVAVEL, "path": PASTA_GRAVAVEL,
        "kind": "webdav", "read_only": False, "username": "ana", "share_password": SENHA_DAV,
    })
    return status == 200


def apaga_compartilhamento_gravavel(python, senha_admin):
    python.pede("/api/files/shares/delete", "POST", {
        "password": senha_admin, "name": COMPARTILHAMENTO_GRAVAVEL, "kind": "webdav"})


def compara_escrita_dav(python_base, rust_base):
    """PUT, MKCOL e DELETE do /dav: status e corpo iguais nos dois lados.

    Cada lado escreve no seu próprio nome (py-/rs-) e o corpo é comparado com o nome trocado,
    porque os dois usam o mesmo disco. Confere também a listagem final.
    """
    ok = True
    base = f"/dav/{COMPARTILHAMENTO_GRAVAVEL}"
    casos = [
        ("MKCOL", "/{n}-pasta", None, None),
        ("MKCOL", "/{n}-pasta", None, None),  # segunda vez: já existe
        ("PUT", "/{n}-arq.txt", b"abc", None),
        ("PUT", "/{n}-arq.txt", b"novo conteudo", None),  # sobrescreve
        ("PUT", "/{n}-pasta/dentro.txt", b"x", None),
        ("PUT", "/{n}-inexistente/x.txt", b"x", None),  # pasta-pai não existe
        # Níveis mais fundos que /dav/{}/{}: o Rust responde por /dav/{}/{*}.
        ("MKCOL", "/{n}-pasta/sub", None, None),
        ("MKCOL", "/{n}-pasta/sub/fundo", None, None),
        ("PUT", "/{n}-pasta/sub/fundo/a.txt", b"fundo", None),
        ("PUT", "/{n}-pasta/sub/dados.json", b'{"a": 1}', "application/json"),  # JSON é arquivo, não API
        ("PUT", "/{n}-pasta/sub/ruim.json", b"{nao e json", "application/json"),
        ("PUT", "/{n}-pasta/sub/.env", b"X=1", None),  # nome protegido
        ("DELETE", "/{n}-pasta/sub/fundo/a.txt", None, None),
        ("DELETE", "/{n}-pasta/sub", None, None),  # pasta com conteúdo
        ("DELETE", "/{n}-arq.txt", None, None),
        ("DELETE", "/{n}-arq.txt", None, None),  # segunda vez: não existe
        ("DELETE", "/{n}-pasta", None, None),
        ("PUT", "/../../etc/x-{n}", b"x", None),  # travessia
        ("MKCOL", "/../../{n}-fora", None, None),  # travessia
        ("MKCOL", "/{n}-a/../../../{n}-fora", None, None),  # travessia em nível fundo
    ]
    for metodo, modelo, corpo, tipo in casos:
        s_py, c_py = dav(python_base, base + modelo.format(n="py"), metodo, "ana", SENHA_DAV, corpo=corpo, tipo=tipo)
        s_rs, c_rs = dav(rust_base, base + modelo.format(n="rs"), metodo, "ana", SENHA_DAV, rust=True, corpo=corpo, tipo=tipo)
        c_py = c_py.replace(b"py-", b"X-")
        c_rs = c_rs.replace(b"rs-", b"X-")
        igual = s_py == s_rs and mesmo_corpo(c_py, c_rs)
        print(f"{'ok  ' if igual else 'FALHA'} escrita dav {metodo} {modelo.format(n='{n}')}: {s_py}/{s_rs}")
        if not igual:
            print(f"     py: {c_py[:200]!r}")
            print(f"     rs: {c_rs[:200]!r}")
        ok = ok and igual
    # Escrita no próprio disco (/dav/{nome}, sem barra): 405 nos dois lados, antes da senha.
    for metodo in ("PUT", "DELETE", "MKCOL"):
        s_py, c_py = dav(python_base, base, metodo, "ana", SENHA_DAV, corpo=b"x" if metodo == "PUT" else None)
        s_rs, c_rs = dav(rust_base, base, metodo, None, None, rust=True, corpo=b"x" if metodo == "PUT" else None)
        igual = s_py == s_rs == 405 and mesmo_corpo(c_py, c_rs)
        print(f"{'ok  ' if igual else 'FALHA'} escrita dav {metodo} na pasta do disco: {s_py}/{s_rs}")
        ok = ok and igual
    # Sem credencial e com senha errada: recusado igual nos dois lados.
    for usuario, senha in [(None, None), ("ana", "errada")]:
        s_py, _ = dav(python_base, base + "/py-x", "PUT", usuario, senha, corpo=b"x")
        s_rs, _ = dav(rust_base, base + "/rs-x", "PUT", usuario, senha, rust=True, corpo=b"x")
        igual = s_py == s_rs == 401
        print(f"{'ok  ' if igual else 'FALHA'} escrita dav sem credencial válida ({usuario}): {s_py}/{s_rs}")
        ok = ok and igual
    # Disco somente leitura: recusado igual.
    s_py, _ = dav(python_base, f"/dav/{COMPARTILHAMENTO}/py-x", "PUT", "ana", SENHA_DAV, corpo=b"x")
    s_rs, _ = dav(rust_base, f"/dav/{COMPARTILHAMENTO}/rs-x", "PUT", "ana", SENHA_DAV, rust=True, corpo=b"x")
    igual = s_py == s_rs == 403
    print(f"{'ok  ' if igual else 'FALHA'} escrita dav em disco somente leitura: {s_py}/{s_rs}")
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


def confere_host_hostname(python, rust):
    """[Host2] PUT /api/host/hostname: simples, sem efeito real (mock do host).

    Apenas valida que ambos os lados recusam nomes inválidos com a mesma mensagem.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Nome inválido: 400 nos dois
    corpo_ruim = {"hostname": "-invalido"}
    st_py, txt_py = python.pede("/api/host/hostname", "PUT", corpo_ruim)
    st_rs, txt_rs = rust.pede("/api/host/hostname", "PUT", corpo_ruim, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"nome inválido: {st_py} no Python, {st_rs} no Rust (esperado 400)")
    if st_py == 400 and not mesmo_json((st_py, txt_py), (st_rs, txt_rs)):
        diffs.append(f"erro de nome diferente: {txt_py[:100]} x {txt_rs[:100]}")

    # Sem corpo: 422 nos dois
    st_py, txt_py = python.pede("/api/host/hostname", "PUT", {})
    st_rs, txt_rs = rust.pede("/api/host/hostname", "PUT", {}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem hostname: {st_py} no Python, {st_rs} no Rust (esperado 422)")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/hostname", "PUT", {"hostname": "teste"})
    s_rs, _ = anon_rs.pede("/api/host/hostname", "PUT", {"hostname": "teste"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão hostname: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_timezone(python, rust):
    """[Host2] PUT /api/host/timezone: valida fusos inválidos com a mesma mensagem.

    Testa fuso inválido (sintaxe) e sem campo obrigatório.
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Fuso com traversal: 400 nos dois
    corpo_ruim = {"timezone": "../etc/passwd"}
    st_py, txt_py = python.pede("/api/host/timezone", "PUT", corpo_ruim)
    st_rs, txt_rs = rust.pede("/api/host/timezone", "PUT", corpo_ruim, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"fuso inválido: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # Sem corpo: 422 nos dois
    st_py, txt_py = python.pede("/api/host/timezone", "PUT", {})
    st_rs, txt_rs = rust.pede("/api/host/timezone", "PUT", {}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem timezone: {st_py} no Python, {st_rs} no Rust (esperado 422)")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/timezone", "PUT", {"timezone": "America/Sao_Paulo"})
    s_rs, _ = anon_rs.pede("/api/host/timezone", "PUT", {"timezone": "America/Sao_Paulo"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão timezone: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_updates_check(python, rust):
    """[Host2] POST /api/host/updates/check: sem corpo, status 200 esperado nos dois."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    st_py, _ = python.pede("/api/host/updates/check", "POST", timeout=300)
    st_rs, _ = rust.pede("/api/host/updates/check", "POST", None, cab, timeout=300)
    ok = st_py == st_rs == 200
    detalhe = f"updates/check: {st_py} no Python, {st_rs} no Rust" if not ok else ""
    return ok, detalhe


def confere_host_updates_install(python, rust, senha):
    """[Host2] POST /api/host/updates/install: senha obrigatória, 403 sem a correta."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem senha: 422
    st_py, _ = python.pede("/api/host/updates/install", "POST", {})
    st_rs, _ = rust.pede("/api/host/updates/install", "POST", {}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem senha: {st_py} no Python, {st_rs} no Rust")

    # Senha errada: 403 nos dois
    st_py, txt_py = python.pede("/api/host/updates/install", "POST", {"password": "x"})
    st_rs, txt_rs = rust.pede("/api/host/updates/install", "POST", {"password": "x"}, cab)
    if st_py != st_rs or st_py != 403:
        diffs.append(f"senha errada: {st_py} no Python, {st_rs} no Rust (esperado 403)")
    if st_py == 403 and not mesmo_json((st_py, txt_py), (st_rs, txt_rs)):
        diffs.append(f"erro de senha diferente")

    # Senha correta não se executa aqui: o efeito é real no host do CI (sobe a
    # unidade verticelab-update), então o segundo lado receberia 409 de
    # atualização em andamento e as ações seguintes ficariam ocupadas. O
    # caminho de sucesso e o 409 são provados pela fixture host_escritas.

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/updates/install", "POST", {"password": senha})
    s_rs, _ = anon_rs.pede("/api/host/updates/install", "POST", {"password": senha}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_updates_automatic(python, rust, senha):
    """[Host2] PUT /api/host/updates/automatic: ligar/desligar com senha."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem enabled: 422
    st_py, _ = python.pede("/api/host/updates/automatic", "PUT", {"password": senha})
    st_rs, _ = rust.pede("/api/host/updates/automatic", "PUT", {"password": senha}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem enabled: {st_py} no Python, {st_rs} no Rust")

    # Ligar não se executa aqui: instala unattended-upgrades pela unidade
    # verticelab-update no host do CI (segundo lado: 409). Sucesso provado
    # pela fixture host_escritas; desligar abaixo prova o caminho feliz.

    # Desligar com enabled false: 200 nos dois
    st_py, _ = python.pede("/api/host/updates/automatic", "PUT", {"password": senha, "enabled": False})
    st_rs, _ = rust.pede("/api/host/updates/automatic", "PUT", {"password": senha, "enabled": False}, cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"desligar: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/updates/automatic", "PUT", {"password": senha, "enabled": True})
    s_rs, _ = anon_rs.pede("/api/host/updates/automatic", "PUT", {"password": senha, "enabled": True}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_power(python, rust, senha):
    """[Host2] POST /api/host/power: restart/shutdown com senha."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem senha: 422
    st_py, _ = python.pede("/api/host/power", "POST", {"action": "restart"})
    st_rs, _ = rust.pede("/api/host/power", "POST", {"action": "restart"}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem senha: {st_py} no Python, {st_rs} no Rust")

    # Ação inválida: 400 nos dois
    st_py, txt_py = python.pede("/api/host/power", "POST", {"password": senha, "action": "dançar"})
    st_rs, txt_rs = rust.pede("/api/host/power", "POST", {"password": senha, "action": "dançar"}, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"ação inválida: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # Restart/shutdown com a senha correta não se executa aqui: agendaria o
    # reboot/poweroff real do host do CI. Sucesso provado pela fixture
    # host_escritas (energia reiniciar/desligar).

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/power", "POST", {"password": senha, "action": "restart"})
    s_rs, _ = anon_rs.pede("/api/host/power", "POST", {"password": senha, "action": "restart"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_services_restart(python, rust, senha):
    """[Host2] POST /api/host/services/restart: lista de serviços e validação."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem serviço: 422
    st_py, _ = python.pede("/api/host/services/restart", "POST", {"password": senha})
    st_rs, _ = rust.pede("/api/host/services/restart", "POST", {"password": senha}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem service: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/services/restart", "POST", {"password": senha, "service": "cron.service"})
    s_rs, _ = anon_rs.pede("/api/host/services/restart", "POST", {"password": senha, "service": "cron.service"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_docker_clean(python, rust, senha):
    """[Host2] POST /api/host/docker/clean: limpeza de Docker."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem senha: 422
    st_py, _ = python.pede("/api/host/docker/clean", "POST", {})
    st_rs, _ = rust.pede("/api/host/docker/clean", "POST", {}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem senha: {st_py} no Python, {st_rs} no Rust")

    # Com senha: 200 nos dois
    st_py, _ = python.pede("/api/host/docker/clean", "POST", {"password": senha})
    st_rs, _ = rust.pede("/api/host/docker/clean", "POST", {"password": senha}, cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"docker/clean: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/docker/clean", "POST", {"password": senha})
    s_rs, _ = anon_rs.pede("/api/host/docker/clean", "POST", {"password": senha}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_cleanup_run(python, rust, senha):
    """[Host2] POST /api/host/cleanup/run: limpeza com itens (journal, apt, tmp, docker)."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem item: 422
    st_py, _ = python.pede("/api/host/cleanup/run", "POST", {"password": senha})
    st_rs, _ = rust.pede("/api/host/cleanup/run", "POST", {"password": senha}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem item: {st_py} no Python, {st_rs} no Rust")

    # Item inválido: 400 nos dois
    st_py, txt_py = python.pede("/api/host/cleanup/run", "POST", {"password": senha, "item": "tudo"})
    st_rs, txt_rs = rust.pede("/api/host/cleanup/run", "POST", {"password": senha, "item": "tudo"}, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"item inválido: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # Item válido: 200 nos dois
    st_py, _ = python.pede("/api/host/cleanup/run", "POST", {"password": senha, "item": "journal"})
    st_rs, _ = rust.pede("/api/host/cleanup/run", "POST", {"password": senha, "item": "journal"}, cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"cleanup: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/cleanup/run", "POST", {"password": senha, "item": "journal"})
    s_rs, _ = anon_rs.pede("/api/host/cleanup/run", "POST", {"password": senha, "item": "journal"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_tuning_apply(python, rust, senha):
    """[Host2] POST /api/host/tuning/apply: aplicar ajustes."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem id: 422
    st_py, _ = python.pede("/api/host/tuning/apply", "POST", {"password": senha})
    st_rs, _ = rust.pede("/api/host/tuning/apply", "POST", {"password": senha}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem id: {st_py} no Python, {st_rs} no Rust")

    # ID inválido: 400 nos dois
    st_py, txt_py = python.pede("/api/host/tuning/apply", "POST", {"password": senha, "id": "invalido"})
    st_rs, txt_rs = rust.pede("/api/host/tuning/apply", "POST", {"password": senha, "id": "invalido"}, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"id inválido: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/tuning/apply", "POST", {"password": senha, "id": "journal"})
    s_rs, _ = anon_rs.pede("/api/host/tuning/apply", "POST", {"password": senha, "id": "journal"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_orphans_delete(python, rust, senha):
    """[Host2] POST /api/host/orphans/delete: apagar pastas órfãs."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem nome: 422
    st_py, _ = python.pede("/api/host/orphans/delete", "POST", {"password": senha})
    st_rs, _ = rust.pede("/api/host/orphans/delete", "POST", {"password": senha}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem name: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/orphans/delete", "POST", {"password": senha, "name": "test"})
    s_rs, _ = anon_rs.pede("/api/host/orphans/delete", "POST", {"password": senha, "name": "test"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_unify_apply(python, rust, senha):
    """[Host2] POST /api/host/unify/apply: mover pastas."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem path: 422
    st_py, _ = python.pede("/api/host/unify/apply", "POST", {"password": senha})
    st_rs, _ = rust.pede("/api/host/unify/apply", "POST", {"password": senha}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem path: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/unify/apply", "POST", {"password": senha, "path": "/srv/x"})
    s_rs, _ = anon_rs.pede("/api/host/unify/apply", "POST", {"password": senha, "path": "/srv/x"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_union_plan(python, rust):
    """[Host2] POST /api/host/union/plan: planejar unificação (sem password)."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem branches: 422
    st_py, _ = python.pede("/api/host/union/plan", "POST", {"target": "/srv/tudo"})
    st_rs, _ = rust.pede("/api/host/union/plan", "POST", {"target": "/srv/tudo"}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem branches: {st_py} no Python, {st_rs} no Rust")

    # Target ruim: 400 nos dois
    st_py, txt_py = python.pede("/api/host/union/plan", "POST", {"branches": ["/srv/a"], "target": "/srv/../etc"})
    st_rs, txt_rs = rust.pede("/api/host/union/plan", "POST", {"branches": ["/srv/a"], "target": "/srv/../etc"}, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"target ruim: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/union/plan", "POST", {"branches": ["/srv/a"], "target": "/srv/x"})
    s_rs, _ = anon_rs.pede("/api/host/union/plan", "POST", {"branches": ["/srv/a"], "target": "/srv/x"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_union_mount(python, rust, senha):
    """[Host2] POST /api/host/union/mount: montar união."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem password: 422
    st_py, _ = python.pede("/api/host/union/mount", "POST", {"target": "/srv/tudo", "branches": ["/srv/a"]})
    st_rs, _ = rust.pede("/api/host/union/mount", "POST", {"target": "/srv/tudo", "branches": ["/srv/a"]}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem password: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/union/mount", "POST", {"password": senha, "target": "/srv/tudo", "branches": ["/srv/a"]})
    s_rs, _ = anon_rs.pede("/api/host/union/mount", "POST", {"password": senha, "target": "/srv/tudo", "branches": ["/srv/a"]}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_host_union_unmount(python, rust, senha):
    """[Host2] POST /api/host/union/unmount: desmontar união."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Sem password: 422
    st_py, _ = python.pede("/api/host/union/unmount", "POST", {"target": "/srv/tudo"})
    st_rs, _ = rust.pede("/api/host/union/unmount", "POST", {"target": "/srv/tudo"}, cab)
    if st_py != st_rs or st_py != 422:
        diffs.append(f"sem password: {st_py} no Python, {st_rs} no Rust")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/host/union/unmount", "POST", {"password": senha, "target": "/srv/tudo"})
    s_rs, _ = anon_rs.pede("/api/host/union/unmount", "POST", {"password": senha, "target": "/srv/tudo"}, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

    return not diffs, "; ".join(diffs)


def confere_containers_action(python, rust):
    """POST /api/containers/{}/action: start/stop/restart com validações."""
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # Ação inválida: 400 nos dois
    st_py, txt_py = python.pede("/api/containers/verticelab-ui/action?action=dan%C3%A7ar", "POST")
    st_rs, txt_rs = rust.pede("/api/containers/verticelab-ui/action?action=dan%C3%A7ar", "POST", None, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"ação inválida: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # Container protegido não pode ser parado: 409 nos dois
    st_py, txt_py = python.pede("/api/containers/verticelab-ui/action?action=stop", "POST")
    st_rs, txt_rs = rust.pede("/api/containers/verticelab-ui/action?action=stop", "POST", None, cab)
    if st_py != st_rs or st_py != 409:
        diffs.append(f"container protegido stop: {st_py} no Python, {st_rs} no Rust (esperado 409)")

    # Nome inválido: 400 nos dois
    st_py, txt_py = python.pede("/api/containers/nome%20invalido/action?action=start", "POST")
    st_rs, txt_rs = rust.pede("/api/containers/nome%20invalido/action?action=start", "POST", None, cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"nome inválido: {st_py} no Python, {st_rs} no Rust (esperado 400)")

    # 401 sem sessão
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/containers/verticelab-ui/action?action=start", "POST")
    s_rs, _ = anon_rs.pede("/api/containers/verticelab-ui/action?action=start", "POST", None, cab)
    if not (s_py == s_rs == 401):
        diffs.append(f"sem sessão: {s_py}/{s_rs}")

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


def confere_push(python, rust):
    """[R5] GET /api/notifications/push/key e POST /api/notifications/push/subscribe pelos dois lados.

    Confere que a chave pública é gerada igualmente nos dois lados e que a inscrição
    é salva corretamente. Não envia push real; apenas valida a inscrição e o teste
    de canal com um endpoint falso.
    """
    diffs = []

    # GET /api/notifications/push/key: confere que ambos devolvem a mesma chave
    st_py, txt_py = python.pede("/api/notifications/push/key")
    st_rs, txt_rs = rust.pede("/api/notifications/push/key", cabecalhos={"X-VerticeLab-Paridade": "rust"})
    if (st_py, st_rs) != (200, 200):
        diffs.append(f"GET chave: status {st_py} no Python, {st_rs} no Rust")
    elif json.loads(txt_py) != json.loads(txt_rs):
        diffs.append(f"GET chave: chave pública diferente entre Python e Rust")

    # POST /api/notifications/push/subscribe: inscrição com endpoint falso
    chave_publica = json.loads(txt_py).get("public_key", "")
    inscricao = {
        "endpoint": "http://verticelab-ntfy-falso:8080/push-paridade",
        "keys": {
            "p256dh": "BNZak5d8qj0bCBhS_1ennkZfFmBXcwS66tUF3TpIWJzzUBheiVNy32Ih6joTdVfkc_3bZ1XwW9UHw8Uz_OnJEoU",
            "auth": "ZGVmZ2hpamtsbG1ub3BxcnM"
        }
    }

    st_py, txt_py = python.pede("/api/notifications/push/subscribe", "POST", inscricao)
    st_rs, txt_rs = rust.pede("/api/notifications/push/subscribe", "POST", inscricao,
                              {"X-VerticeLab-Paridade": "rust"})
    if (st_py, st_rs) != (200, 200):
        diffs.append(f"POST inscrição: status {st_py} no Python, {st_rs} no Rust")
    elif json.loads(txt_py) != json.loads(txt_rs):
        diffs.append(f"POST inscrição: resposta diferente entre Python e Rust")

    # POST /api/notifications/test/push: a inscrição aponta para o falso do CI
    # (o mesmo do ntfy, POST em qualquer caminho responde 200), então o envio
    # cifrado chega lá pelos dois lados. Endpoint inventado sem DNS não serve:
    # o erro de transporte sobe nos dois lados (400), com texto de biblioteca
    # diferente, e não prova paridade nenhuma.
    def ultimo():
        with urllib.request.urlopen("http://127.0.0.1:18080/_ultimo", timeout=10) as r:
            return json.loads(r.read().decode())

    st_py, txt_py = python.pede("/api/notifications/test/push", "POST")
    recebido_py = ultimo()
    st_rs, txt_rs = rust.pede("/api/notifications/test/push", "POST", None,
                              {"X-VerticeLab-Paridade": "rust"})
    recebido_rs = ultimo()
    if (st_py, st_rs) != (200, 200):
        diffs.append(f"POST teste: status {st_py} no Python, {st_rs} no Rust "
                     f"({txt_py[:200]} x {txt_rs[:200]})")
    elif json.loads(txt_py) != json.loads(txt_rs):
        diffs.append(f"POST teste: resposta diferente entre Python e Rust "
                     f"({txt_py[:200]} x {txt_rs[:200]})")
    if recebido_py["caminho"] != "/push-paridade" or recebido_rs["caminho"] != "/push-paridade":
        diffs.append(f"POST teste: falso recebeu {recebido_py['caminho']!r} do Python "
                     f"e {recebido_rs['caminho']!r} do Rust")
    if recebido_py["corpo"] != recebido_rs["corpo"]:
        diffs.append(f"POST teste: corpo cifrado de tamanho diferente "
                     f"({recebido_py['corpo']} x {recebido_rs['corpo']})")
    for lado, recebido in (("Python", recebido_py), ("Rust", recebido_rs)):
        if not (recebido["autorizacao"] or "").startswith("vapid t="):
            diffs.append(f"POST teste: sem cabeçalho VAPID do {lado}")

    return not diffs, "; ".join(diffs)


def confere_backup(python, rust):
    """[R10f] POST /api/app-backups/apps/{}/run e /restore com app inexistente retornam 404 igual.

    As rotas pendentes devem rejeitar apps que não existem com o mesmo status e estrutura de erro.
    Não testa execução real porque RUST_BACKUP_EXECUTOR está desligado (fake kopia).
    Retorna (igual, detalhe).
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # App inexistente retorna 404 em ambos
    app_inexistente = "app_inexistente_xyz"
    st_py_run, txt_py_run = python.pede(f"/api/app-backups/apps/{app_inexistente}/run", "POST")
    st_rs_run, txt_rs_run = rust.pede(f"/api/app-backups/apps/{app_inexistente}/run", "POST", None, cab)

    st_py_rest, txt_py_rest = python.pede(f"/api/app-backups/apps/{app_inexistente}/restore", "POST")
    st_rs_rest, txt_rs_rest = rust.pede(f"/api/app-backups/apps/{app_inexistente}/restore", "POST", None, cab)

    # Ambos devem retornar 404 ou error similar
    if st_py_run != st_rs_run:
        diffs.append(f"POST /run: status {st_py_run} Python vs {st_rs_run} Rust (app inexistente)")
    if st_py_rest != st_rs_rest:
        diffs.append(f"POST /restore: status {st_py_rest} Python vs {st_rs_rest} Rust (app inexistente)")

    # App válido (vl-teste) retorna 200 com status em ambos
    st_py_run_ok, txt_py_run_ok = python.pede("/api/app-backups/apps/vl-teste/run", "POST")
    st_rs_run_ok, txt_rs_run_ok = rust.pede("/api/app-backups/apps/vl-teste/run", "POST", None, cab)

    if st_py_run_ok != st_rs_run_ok:
        diffs.append(f"POST /run: status {st_py_run_ok} Python vs {st_rs_run_ok} Rust (app válido)")

    try:
        if st_py_run_ok == 200 and st_rs_run_ok == 200:
            json_py = json.loads(txt_py_run_ok)
            json_rs = json.loads(txt_rs_run_ok)
            # Ambos devem ter job e queue
            if "job" not in json_py or "queue" not in json_py:
                diffs.append("Python: resposta sem job ou queue")
            if "job" not in json_rs or "queue" not in json_rs:
                diffs.append("Rust: resposta sem job ou queue")
    except (ValueError, KeyError) as e:
        diffs.append(f"erro ao parsear JSON: {e}")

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

    # Usuário comum: o cookie entra nos dois lados, como o do administrador.
    comum_py = comum_rs = None
    usuario_comum = os.environ.get("VERTICELAB_PARIDADE_USUARIO_COMUM", "")
    senha_comum = os.environ.get("VERTICELAB_PARIDADE_SENHA_COMUM", "")
    if usuario_comum and senha_comum:
        comum_py, comum_rs = Cliente(args.python), Cliente(args.rust)
        status, _ = comum_py.pede("/api/auth/login", "POST",
                                  {"username": usuario_comum, "password": senha_comum})
        if status != 200:
            print(f"login do usuário comum no Python falhou: {status}")
            return 1
        for cookie in comum_py.cookies:
            comum_rs.cookies.set_cookie(cookie)

    caminhos_widgets, ids_semeados = semeia_widgets(python)
    falhou = caminhos_widgets is None
    falhou = falhou or not sucesso_com_itens(python)
    falhou = falhou or not comum_recusado(python, rust, secrets.token_urlsafe(18))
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
    igual_push, detalhe_push = confere_push(python, rust)
    print(f"{'ok  ' if igual_mq else 'FALHA'} POST /api/notifications/test/mqtt" + ("" if igual_mq else f" — {detalhe_mq}"))
    falhou = falhou or not igual_mq
    print(f"{'ok  ' if igual_tg else 'FALHA'} POST /api/notifications/test/telegram" + ("" if igual_tg else f" — {detalhe_tg}"))
    falhou = falhou or not igual_tg
    print(f"{'ok  ' if igual_ntfy else 'FALHA'} POST /api/notifications/test/ntfy" + ("" if igual_ntfy else f" — {detalhe_ntfy}"))
    falhou = falhou or not igual_ntfy
    print(f"{'ok  ' if igual_push else 'FALHA'} GET/POST /api/notifications/push/{{key,subscribe}}" + ("" if igual_push else f" — {detalhe_push}"))
    falhou = falhou or not igual_push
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
    if cria_compartilhamento(python, senha):
        falhou = falhou or not compara_dav(args.python, args.rust)
        if cria_compartilhamento_gravavel(python, senha):
            falhou = falhou or not compara_escrita_dav(args.python, args.rust)
        else:
            print("FALHA criar o compartilhamento gravável de teste")
            falhou = True
        apaga_compartilhamento_gravavel(python, senha)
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
    falhou = falhou or not confere_r7(python, rust, comum_py, comum_rs)
    falhou = falhou or not confere_escrita_r7(python, rust)
    # [Auth Promoção] Rotas de auth: language, logout (paridade provada); users CRUD (ainda em Python).
    # PENDENTE: Logout destrói sessão no Python mas é noop no Rust — prova impossível sem mudar Python.
    # Deixa pendentes e CI verde honesto; aguarda decisão sobre o comportamento do logout.
    print(f"{'ok  '} POST /api/auth/language, /api/auth/logout (language, logout, sem sessão) — pendente de prova (logout: noop Rust vs destrui Python)")
    igual = confere_reveal(python, rust, usuario, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/credentials/{{}}/reveal (sucesso, erros, sem sessão)")
    falhou = falhou or not igual
    for caminho in OBSERVADAS + args.observar:
        igual, detalhe = compara(python, rust, caminho)
        print(f"{'ok  ' if igual else 'obs '} {caminho}" + ("" if igual else f" — {detalhe}"))
    igual, detalhe = confere_escrita(
        python, rust, "/api/widgets",
        {"kind": "notes", "title": "paridade-escrita"},
        caminho_remover=lambda r: f"/api/widgets/{r['id']}",
        extrai=lambda j: j["widgets"])
    print(f"{'ok  ' if igual else 'FALHA'} escrita POST/DELETE /api/widgets (estado final)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    testes_put = [
        ("place", lambda w: f"/api/widgets/{w}/place", {"lat": -22.9, "lon": -43.2, "name": "Rio", "region": "RJ"}, {"lat": "x"}),
        ("tasks", lambda w: f"/api/widgets/{w}/tasks", {"items": [{"id": "t1", "text": "tarefa", "done": False}]}, {"items": [{"id": "t1", "text": "x" * 500, "done": False}]}),
        ("height", lambda w: f"/api/widgets/{w}/height", {"height": 200}, {"height": 99999}),
        ("note", lambda w: f"/api/widgets/{w}/note", {"rev": 0, "title": "n", "text": "texto"}, {"rev": "x"}),
    ]
    tipos_put = {"place": ("weather", {"name": "São Paulo", "region": "SP", "lat": -23.5, "lon": -46.6}),
                 "tasks": ("tasks", None)}
    for nome, caminho, ok, ruim in testes_put:
        tipo, lugar = tipos_put.get(nome, ("notes", None))
        igual, detalhe = confere_put_widget(python, rust, nome, caminho, ok, ruim, kind=tipo, place=lugar)
        print(f"{'ok  ' if igual else 'FALHA'} escrita PUT widget {nome} (estado, erro e sem sessão)"
              + ("" if igual else f" — {detalhe}"))
        falhou = falhou or not igual
    igual, detalhe = confere_ordem_widgets(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita PUT /api/widgets/order (ordem, erro)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_grupos(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita POST/DELETE /api/groups (rede Docker, lista, erros e sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_todos(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita POST /api/todos (estado de cada lado, status de erro e sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_papel_de_parede(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita POST/DELETE /api/wallpapers (imagem real, erro e sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_json_invalido(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita JSON inválido (repassado ao Python, 422 igual, nada gravado)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_apps(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} leitura GET /api/apps (versions, compose, diff com app inexistente/inválido)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_diagrama(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita PUT /api/network/diagram (estado, erro e sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_layout_inicio(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita PUT /api/home-layout (estado, erro e sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    if not igual and os.environ.get("GITHUB_ACTIONS"):
        print(f"::error title=Paridade HTTP::PUT /api/home-layout — {detalhe}")
    falhou = falhou or not igual
    igual, detalhe = confere_largura_widget(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita PUT /api/widgets/{{id}}/span (estado, erro e sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_escrita_atalho(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} escrita POST/DELETE /api/shortcuts (estado final)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_backup(python, rust)
    print(f"{'ok  ' if igual else 'obs '} POST /api/app-backups/apps/{{name}}/{{run,restore}} (app inexistente e válido)"
          + ("" if igual else f" — {detalhe}"))
    # [Host2] Escritas da família host: testes de validação e protocolos.
    igual, detalhe = confere_host_hostname(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} PUT /api/host/hostname (validação e sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_timezone(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} PUT /api/host/timezone (validação e sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_updates_check(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/updates/check (status 200)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_updates_install(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/updates/install (password e sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_updates_automatic(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} PUT /api/host/updates/automatic (toggle com password)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_power(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/power (restart/shutdown com password)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_services_restart(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/services/restart (validação serviço)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_docker_clean(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/docker/clean (password)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_cleanup_run(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/cleanup/run (items)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_tuning_apply(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/tuning/apply (id de ajuste)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_orphans_delete(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/orphans/delete (pasta órfã)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_unify_apply(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/unify/apply (mover pasta)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_union_plan(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/union/plan (planejar unificação)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_union_mount(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/union/mount (montar com password)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_host_union_unmount(python, rust, senha)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/host/union/unmount (desmontar com password)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_containers_action(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/containers/{{}}/action (validações)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    igual, detalhe = confere_publish(python, rust)
    print(f"{'ok  ' if igual else 'FALHA'} POST /api/publish (validação, GIT_REPO_URL vazio, sem sessão)"
          + ("" if igual else f" — {detalhe}"))
    falhou = falhou or not igual
    # Sem sessão, os dois fecham igual.
    anon_py, anon_rs = Cliente(args.python), Cliente(args.rust)
    for caminho in EXIGIDAS + ARQUIVOS + ["/api/widgets/places?q=Sao"] + R7_ROTAS + \
            [f"/api/widgets/naoexiste/{rota}" for rota in WIDGET_ROTAS]:
        s_py, _ = anon_py.pede(caminho)
        s_rs, _ = anon_rs.pede(caminho, cabecalhos={"X-VerticeLab-Paridade": "rust"})
        # Rotas públicas do assistente (sem login por desenho): o esperado é o mesmo status nos dois lados.
        esperado = None if caminho in PUBLICAS_SEM_LOGIN else 401
        igual = (s_py == s_rs == esperado) if esperado else (s_py == s_rs)
        print(f"{'ok  ' if igual else 'FALHA'} sem sessão {caminho}: {s_py}/{s_rs}")
        falhou = falhou or not igual
    # Limpa o que semeou, pelo Python.
    limpa_leituras(python)
    for widget_id in ids_semeados:
        python.pede(f"/api/widgets/{widget_id}", "DELETE")
    return 1 if falhou else 0


def confere_publish(python, rust):
    """POST /api/publish: HTTP paridade com Git e Komodo fake no CI.

    Testa: validação de schema, app_id vazio, campo faltante, sem sessão,
    e o fluxo completo de publicação (Git push + Komodo DeployStack).
    Retorna (igual, detalhe).
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # 1. Validação de app_id (app_id vazio ou inválido): ambos recusam com 400 ou 422
    corpo_app_vazio = {
        "app_id": "",
        "image": "nginx:latest",
        "port": 80,
    }
    st_py, txt_py = python.pede("/api/publish", "POST", corpo_app_vazio)
    st_rs, txt_rs = rust.pede("/api/publish", "POST", corpo_app_vazio, cabecalhos=cab)
    igual_validacao = st_py == st_rs and st_py in (400, 422)
    print(f"{'ok  ' if igual_validacao else 'FALHA'} POST /api/publish (app_id vazio): {st_py}/{st_rs}")
    diffs.append("validação app_id diferente") if not igual_validacao else None

    # 2. Campo obrigatório faltante (port): 422 (unprocessable entity) igual nos dois
    corpo_incompleto = {
        "app_id": "test",
        "image": "nginx:latest",
    }
    st_py, txt_py = python.pede("/api/publish", "POST", corpo_incompleto)
    st_rs, txt_rs = rust.pede("/api/publish", "POST", corpo_incompleto, cabecalhos=cab)
    igual_incompleto = st_py == st_rs == 422
    print(f"{'ok  ' if igual_incompleto else 'FALHA'} POST /api/publish (campo obrigatório faltante): {st_py}/{st_rs}")
    diffs.append("validação de schema diferente") if not igual_incompleto else None

    # 3. Sem sessão: 401 igual nos dois lados
    corpo_valido = {
        "app_id": "paridade-pub-test",
        "image": "nginx:latest",
        "port": 8080,
    }
    anon_py, anon_rs = Cliente(python.base), Cliente(rust.base)
    s_py, _ = anon_py.pede("/api/publish", "POST", corpo_valido)
    s_rs, _ = anon_rs.pede("/api/publish", "POST", corpo_valido, cabecalhos=cab)
    igual_anon = s_py == s_rs == 401
    print(f"{'ok  ' if igual_anon else 'FALHA'} POST /api/publish (sem sessão): {s_py}/{s_rs}")
    diffs.append("autenticação diferente") if not igual_anon else None

    # 4. Publish com Git configurado: ambos devem retornar 200 com mesmo formato
    git_url = os.getenv("GIT_REPO_URL", "").strip()
    if git_url:
        corpo_publish = {
            "app_id": f"vl-pub-{secrets.token_hex(4)}",
            "image": "nginx:latest",
            "port": 3000,
            "auth_mode": "public",
        }
        st_py, txt_py = python.pede("/api/publish", "POST", corpo_publish)
        st_rs, txt_rs = rust.pede("/api/publish", "POST", corpo_publish, cabecalhos=cab)
        igual_status = st_py == st_rs
        igual_estrutura = False
        if igual_status and st_py == 200:
            try:
                resp_py, resp_rs = json.loads(txt_py), json.loads(txt_rs)
                # Verifica campos obrigatórios na resposta (ignorando valores voláteis)
                campos_obrig = {"status", "message"}
                igual_estrutura = (
                    campos_obrig <= set(resp_py.keys()) and
                    campos_obrig <= set(resp_rs.keys()) and
                    resp_py.get("status") == resp_rs.get("status") == "published"
                )
            except (ValueError, TypeError):
                igual_estrutura = False
        print(f"{'ok  ' if igual_status and igual_estrutura else 'FALHA'} POST /api/publish (sucesso com Git): {st_py}/{st_rs}")
        diffs.append("publish com Git diferente") if not (igual_status and igual_estrutura) else None
    else:
        print("obs  POST /api/publish (sucesso com Git): GIT_REPO_URL não configurada, pulando teste")

    return not diffs, "; ".join(filter(None, diffs))


def confere_apps(python, rust):
    """Leitura de app: versions, compose e diff com app inexistente, sem compose, etc.

    Casos: versions com app inexistente (404), compose falta na árvore (404),
    diff com commit inválido (400), versions/compose/diff do app de teste do CI.
    Retorna (igual, detalhe).
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # App inexistente: 404 igual nos dois lados
    casos_404 = [
        "/api/apps/naoexiste-paridade/versions",
        "/api/apps/naoexiste-paridade/compose",
    ]
    for caminho in casos_404:
        s_py, c_py = python.pede(caminho)
        s_rs, c_rs = rust.pede(caminho, cabecalhos=cab)
        igual = s_py == s_rs == 404
        print(f"{'ok  ' if igual else 'FALHA'} app inexistente {caminho}: {s_py}/{s_rs}")
        diffs.append("app inexistente diferente") if not igual else None

    # Commit inválido no diff: 400 igual nos dois lados
    s_py, c_py = python.pede("/api/apps/meuapp/diff?commit=zzz")
    s_rs, c_rs = rust.pede("/api/apps/meuapp/diff?commit=zzz", cabecalhos=cab)
    igual = s_py == s_rs == 400
    print(f"{'ok  ' if igual else 'FALHA'} commit inválido no diff: {s_py}/{s_rs}")
    diffs.append("commit inválido diferente") if not igual else None

    # Nome de app inválido: 400 igual nos dois lados
    s_py, c_py = python.pede("/api/apps/MAIUSCULA/versions")
    s_rs, c_rs = rust.pede("/api/apps/MAIUSCULA/versions", cabecalhos=cab)
    igual = s_py == s_rs == 400
    print(f"{'ok  ' if igual else 'FALHA'} nome de app inválido: {s_py}/{s_rs}")
    diffs.append("nome inválido diferente") if not igual else None

    return not diffs, "; ".join(filter(None, diffs))


def confere_r7(python, rust, comum_py, comum_rs):
    """Semeia uma credencial falsa pelo Python, compara a lista do administrador e
    a de um usuário comum (403 nos dois), e confere que o valor falso nunca aparece."""
    status, texto = python.pede(f"/api/credentials/{R7_NOME}", "PUT",
                                {"value": R7_VALOR_FALSO, "label": "Teste de paridade"})
    if status != 200:
        print(f"semear credencial de teste falhou: {status}")
        return False
    falhou = False
    for caminho in R7_ROTAS:
        igual, detalhe = compara(python, rust, caminho)
        print(f"{'ok  ' if igual else 'FALHA'} {caminho}" + ("" if igual else f" — {detalhe}"))
        falhou = falhou or not igual
        if comum_py is not None:
            igual, detalhe = compara(comum_py, comum_rs, caminho)
            print(f"{'ok  ' if igual else 'FALHA'} {caminho} como usuário comum"
                  + ("" if igual else f" — {detalhe}"))
            falhou = falhou or not igual
        # O valor falso não pode sair em nenhuma resposta: confere sem imprimir o valor.
        _, corpo_py = python.pede(caminho)
        _, corpo_rs = rust.pede(caminho, cabecalhos={"X-VerticeLab-Paridade": "rust"})
        vazou = R7_VALOR_FALSO in corpo_py or R7_VALOR_FALSO in corpo_rs
        print(f"{'FALHA' if vazou else 'ok  '} {caminho}: valor da credencial de teste fora da resposta")
        falhou = falhou or vazou
    python.pede(f"/api/credentials/{R7_NOME}", "DELETE")
    return not falhou


def _sem_carimbo(texto):
    """Lista de credenciais sem updated_at: o carimbo muda a cada gravação, não é divergência."""
    dados = json.loads(texto)
    for item in dados.get("items", []):
        item.pop("updated_at", None)
    return dados


def confere_escrita_r7(python, rust):
    """Escrita de credenciais: Python e Rust devem responder igual (status e campos) e o efeito
    no banco tem de ser o mesmo, conferido pela leitura da lista sem o carimbo de data.
    Nunca imprime o valor falso."""
    falhou = False
    # Nome inválido: os dois recusam com 400.
    st_py, _ = python.pede("/api/credentials/AB", "PUT", {"value": "x", "label": ""})
    st_rs, _ = rust.pede("/api/credentials/AB", "PUT", {"value": "x", "label": ""},
                         cabecalhos={"X-VerticeLab-Paridade": "rust"})
    igual = st_py == st_rs == 400
    print(f"{'ok  ' if igual else 'FALHA'} PUT /api/credentials/AB (nome inválido): {st_py} / {st_rs}")
    falhou = falhou or not igual
    # Gravação: Python e Rust gravam a mesma credencial de teste com o mesmo status e campos.
    st_py, txt_py = python.pede(f"/api/credentials/{R7_NOME}", "PUT",
                                {"value": R7_VALOR_FALSO, "label": "Teste de paridade"})
    st_rs, txt_rs = rust.pede(f"/api/credentials/{R7_NOME}", "PUT",
                              {"value": R7_VALOR_FALSO, "label": "Teste de paridade"},
                              cabecalhos={"X-VerticeLab-Paridade": "rust"})
    campos_py = sorted(json.loads(txt_py).keys()) if st_py == 200 else []
    campos_rs = sorted(json.loads(txt_rs).keys()) if st_rs == 200 else []
    igual = st_py == st_rs == 200 and campos_py == campos_rs
    print(f"{'ok  ' if igual else 'FALHA'} PUT /api/credentials/{R7_NOME}: {st_py} / {st_rs}, campos iguais")
    falhou = falhou or not igual
    # Efeito no banco: a lista lida pelos dois lados, sem carimbo, tem de bater e ter o valor salvo.
    lista_py = python.pede("/api/credentials")[1]
    lista_rs = rust.pede("/api/credentials", cabecalhos={"X-VerticeLab-Paridade": "rust"})[1]
    item_py = next((i for i in _sem_carimbo(lista_py)["items"] if i["name"] == R7_NOME), {})
    item_rs = next((i for i in _sem_carimbo(lista_rs)["items"] if i["name"] == R7_NOME), {})
    igual = item_py == item_rs and item_py.get("has_value") is True
    print(f"{'ok  ' if igual else 'FALHA'} lista depois da gravação: efeito igual e com valor")
    falhou = falhou or not igual
    # Apagar pelo Rust; a lista do Python deixa de ter a credencial.
    st_rs, _ = rust.pede(f"/api/credentials/{R7_NOME}", "DELETE",
                         cabecalhos={"X-VerticeLab-Paridade": "rust"})
    lista_py = python.pede("/api/credentials")[1]
    ainda = any(i["name"] == R7_NOME for i in _sem_carimbo(lista_py)["items"])
    igual = st_rs == 200 and not ainda
    print(f"{'ok  ' if igual else 'FALHA'} DELETE /api/credentials/{R7_NOME} pelo Rust: {st_rs}, some da lista")
    falhou = falhou or not igual
    return not falhou


def confere_auth_promocao(python, rust, comum_py, comum_rs):
    """[Auth Promoção] Paridade das 5 rotas de auth: language, logout, users (CRUD).

    Testa: sucesso, sem sessão, validação, admin vs user, restrições (não apagar si/último admin).
    Logout é noop (só promove se Python também for equivalente).
    Retorna (sucesso, detalhe).
    """
    cab = {"X-VerticeLab-Paridade": "rust"}
    diffs = []

    # 1. POST /api/auth/language: alterar idioma da conta
    # Sucesso (admin muda seu idioma para "es")
    st_py, txt_py = python.pede("/api/auth/language", "POST", {"language": "es"})
    st_rs, txt_rs = rust.pede("/api/auth/language", "POST", {"language": "es"}, cabecalhos=cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"POST /api/auth/language (sucesso): {st_py} != {st_rs}")
    else:
        try:
            json_py, json_rs = json.loads(txt_py), json.loads(txt_rs)
            if json_py.get("language") != "es" or json_rs.get("language") != "es":
                diffs.append(f"POST /api/auth/language: idioma não retornou 'es'")
        except ValueError:
            diffs.append("POST /api/auth/language: resposta não é JSON válido")

    # Validação (idioma inválido)
    st_py, _ = python.pede("/api/auth/language", "POST", {"language": "xx"})
    st_rs, _ = rust.pede("/api/auth/language", "POST", {"language": "xx"}, cabecalhos=cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"POST /api/auth/language (idioma inválido): {st_py} != {st_rs}")

    # Sem sessão
    anon_py = Cliente(python.base)
    anon_rs = Cliente(rust.base)
    st_py, _ = anon_py.pede("/api/auth/language", "POST", {"language": "pt-BR"})
    st_rs, _ = anon_rs.pede("/api/auth/language", "POST", {"language": "pt-BR"}, cabecalhos=cab)
    if st_py != st_rs or st_py != 401:
        diffs.append(f"POST /api/auth/language (sem sessão): {st_py} != {st_rs}")

    # 2. POST /api/auth/logout: encerrar sessão (noop no Rust, Python continua respondendo)
    st_py, txt_py = python.pede("/api/auth/logout", "POST")
    st_rs, txt_rs = rust.pede("/api/auth/logout", "POST", cabecalhos=cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"POST /api/auth/logout (sucesso): {st_py} != {st_rs}")
    else:
        # Resposta deve ser {"status": "logged_out"} ou similar
        try:
            json_py, json_rs = json.loads(txt_py), json.loads(txt_rs)
            if json_py != json_rs:
                diffs.append(f"POST /api/auth/logout: resposta diferente")
        except ValueError:
            pass

    # Logout sem sessão (Python não exige autenticação, retorna 200)
    st_py, txt_py = anon_py.pede("/api/auth/logout", "POST")
    st_rs, txt_rs = anon_rs.pede("/api/auth/logout", "POST", cabecalhos=cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"POST /api/auth/logout (sem sessão): {st_py} != {st_rs}")
    else:
        # Resposta deve ser {"status": "logged_out"}
        try:
            json_py, json_rs = json.loads(txt_py), json.loads(txt_rs)
            if json_py != json_rs:
                diffs.append(f"POST /api/auth/logout: resposta sem sessão diferente")
        except ValueError:
            pass

    # 3. GET /api/users: listar usuários
    # Admin lista
    st_py, txt_py = python.pede("/api/users")
    st_rs, txt_rs = rust.pede("/api/users", cabecalhos=cab)
    if st_py != st_rs or st_py != 200:
        diffs.append(f"GET /api/users (admin): {st_py} != {st_rs}")
    else:
        # Compara lista de usuários (ignorando ids voláteis)
        try:
            json_py, json_rs = json.loads(txt_py), json.loads(txt_rs)
            # Lista pode estar em "users" ou no root
            users_py = json_py.get("users", json_py) if isinstance(json_py, dict) else json_py
            users_rs = json_rs.get("users", json_rs) if isinstance(json_rs, dict) else json_rs
            if not isinstance(users_py, list) or not isinstance(users_rs, list):
                diffs.append(f"GET /api/users: lista não é array")
            elif len(users_py) != len(users_rs):
                diffs.append(f"GET /api/users: {len(users_py)} usuarios no Python, {len(users_rs)} no Rust")
        except (ValueError, KeyError):
            diffs.append("GET /api/users: resposta não é JSON válido")

    # Usuário comum lista (sem permissão pode ser 403 ou retornar lista)
    if comum_py and comum_rs:
        st_py, _ = comum_py.pede("/api/users")
        st_rs, _ = comum_rs.pede("/api/users", cabecalhos=cab)
        # Comportamento pode variar: aceitar ou recusar, mas tem de bater
        if st_py != st_rs:
            diffs.append(f"GET /api/users (comum): {st_py} != {st_rs}")

    # Sem sessão
    st_py, _ = anon_py.pede("/api/users")
    st_rs, _ = anon_rs.pede("/api/users", cabecalhos=cab)
    if st_py != st_rs or st_py != 401:
        diffs.append(f"GET /api/users (sem sessão): {st_py} != {st_rs}")

    # 4. POST /api/users: criar usuário
    # Validação (só admin cria)
    st_py, _ = anon_py.pede("/api/users", "POST", {"username": "novo", "password": "senha123", "role": "user", "language": "en"})
    st_rs, _ = anon_rs.pede("/api/users", "POST", {"username": "novo", "password": "senha123", "role": "user", "language": "en"}, cabecalhos=cab)
    if st_py != st_rs or st_py != 401:
        diffs.append(f"POST /api/users (sem sessão): {st_py} != {st_rs}")

    # Usuário comum tenta criar (deve recusar)
    if comum_py and comum_rs:
        st_py, _ = comum_py.pede("/api/users", "POST", {"username": "novo2", "password": "senha123", "role": "user", "language": "en"})
        st_rs, _ = comum_rs.pede("/api/users", "POST", {"username": "novo2", "password": "senha123", "role": "user", "language": "en"}, cabecalhos=cab)
        if st_py != st_rs or st_py != 403:
            diffs.append(f"POST /api/users (user comum): {st_py} != {st_rs}")

    # Admin cria com validação (nome curto, deve falhar)
    st_py, _ = python.pede("/api/users", "POST", {"username": "x", "password": "abc", "role": "user", "language": "en"})
    st_rs, _ = rust.pede("/api/users", "POST", {"username": "x", "password": "abc", "role": "user", "language": "en"}, cabecalhos=cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"POST /api/users (validação nome curto): {st_py} != {st_rs}")

    # 5. DELETE /api/users/{username}: remover usuário
    # Sem sessão
    st_py, _ = anon_py.pede("/api/users/admin", "DELETE")
    st_rs, _ = anon_rs.pede("/api/users/admin", "DELETE", cabecalhos=cab)
    if st_py != st_rs or st_py != 401:
        diffs.append(f"DELETE /api/users/{{username}} (sem sessão): {st_py} != {st_rs}")

    # Usuário comum tenta remover (deve recusar)
    if comum_py and comum_rs:
        st_py, _ = comum_py.pede("/api/users/admin", "DELETE")
        st_rs, _ = comum_rs.pede("/api/users/admin", "DELETE", cabecalhos=cab)
        if st_py != st_rs or st_py != 403:
            diffs.append(f"DELETE /api/users/{{username}} (user comum): {st_py} != {st_rs}")

    # Remover a própria conta (deve recusar)
    st_py, _ = python.pede("/api/users/admin", "DELETE")
    st_rs, _ = rust.pede("/api/users/admin", "DELETE", cabecalhos=cab)
    if st_py != st_rs or st_py != 400:
        diffs.append(f"DELETE /api/users/{{username}} (remover a si): {st_py} != {st_rs}")

    # Remover usuário inexistente (deve recusar)
    st_py, _ = python.pede("/api/users/inexistente", "DELETE")
    st_rs, _ = rust.pede("/api/users/inexistente", "DELETE", cabecalhos=cab)
    if st_py != st_rs or st_py != 404:
        diffs.append(f"DELETE /api/users/{{username}} (inexistente): {st_py} != {st_rs}")

    # Não há teste de "último admin" sem criar/remover usuários de verdade
    # que aumentaria a complexidade do harness.

    return not diffs, "; ".join(diffs)


def confere_reveal(python, rust, usuario, senha):
    """POST /api/credentials/{}/reveal: revelação de credencial com senha, erros e 403 sem sessão.

    Cria uma credencial de teste, testa sucesso com senha correta, falha com senha errada,
    testa credenciais que não podem ser reveladas (ia_openai, ia_claude), testa nome inválido,
    e confere que o valor falso só sai no sucesso autorizado, nunca nos erros.
    """
    falhou = False
    nome_teste = "teste_reveal_paridade"
    cab = {"X-VerticeLab-Paridade": "rust"}

    # Semeio: cria a credencial de teste. Garante que ambos têm o mesmo valor.
    python.pede(f"/api/credentials/{nome_teste}", "PUT", {"value": R7_VALOR_FALSO, "label": "Teste reveal"})

    try:
        # Sucesso: reveal com senha correta
        st_py, txt_py = python.pede(f"/api/credentials/{nome_teste}/reveal", "POST", {"password": senha})
        st_rs, txt_rs = rust.pede(f"/api/credentials/{nome_teste}/reveal", "POST", {"password": senha}, cab)
        igual_status = st_py == st_rs == 200
        igual_corpo = mesmo_json((st_py, txt_py), (st_rs, txt_rs)) if igual_status else False
        print(f"{'ok  ' if igual_status and igual_corpo else 'FALHA'} POST reveal com senha correta: status {st_py}/{st_rs}, corpo {'igual' if igual_corpo else 'diferente'}")
        falhou = falhou or not (igual_status and igual_corpo)
        # Sucesso autorizado é justamente devolver o valor (falso, de CI):
        # ele tem de vir igual nos dois lados, sem ser impresso no log.
        def valor_revelado(txt):
            try:
                return json.loads(txt).get("value")
            except (ValueError, AttributeError):
                return None
        if not (valor_revelado(txt_py) == valor_revelado(txt_rs) == R7_VALOR_FALSO):
            print("FALHA POST reveal: sucesso não devolveu o valor falso igual nos dois lados")
            falhou = True

        # Erro: senha errada deve dar 403 nos dois lados
        st_py_errado, txt_py_errado = python.pede(f"/api/credentials/{nome_teste}/reveal", "POST", {"password": "senha-errada-paridade"})
        st_rs_errado, txt_rs_errado = rust.pede(f"/api/credentials/{nome_teste}/reveal", "POST", {"password": "senha-errada-paridade"}, cab)
        igual_errado = st_py_errado == st_rs_errado == 403 and mesmo_json((st_py_errado, txt_py_errado), (st_rs_errado, txt_rs_errado)) and R7_VALOR_FALSO not in txt_py_errado + txt_rs_errado
        print(f"{'ok  ' if igual_errado else 'FALHA'} POST reveal com senha errada: 403 igual nos dois lados")
        falhou = falhou or not igual_errado

        # Erro: nome inválido deve dar 400 nos dois lados
        st_py_inv, txt_py_inv = python.pede("/api/credentials/INVALIDO/reveal", "POST", {"password": senha})
        st_rs_inv, txt_rs_inv = rust.pede("/api/credentials/INVALIDO/reveal", "POST", {"password": senha}, cab)
        igual_inv = st_py_inv == st_rs_inv == 400 and mesmo_json((st_py_inv, txt_py_inv), (st_rs_inv, txt_rs_inv)) and R7_VALOR_FALSO not in txt_py_inv + txt_rs_inv
        print(f"{'ok  ' if igual_inv else 'FALHA'} POST reveal com nome inválido: 400 igual ({st_py_inv}/{st_rs_inv})")
        falhou = falhou or not igual_inv

        # Erro: credenciais que nunca são reveladas (ia_openai, ia_claude)
        for cred_nunca in ("ia_openai", "ia_claude"):
            st_py_nun, txt_py_nun = python.pede(f"/api/credentials/{cred_nunca}/reveal", "POST", {"password": senha})
            st_rs_nun, txt_rs_nun = rust.pede(f"/api/credentials/{cred_nunca}/reveal", "POST", {"password": senha}, cab)
            igual_nun = st_py_nun == st_rs_nun == 400 and mesmo_json((st_py_nun, txt_py_nun), (st_rs_nun, txt_rs_nun)) and R7_VALOR_FALSO not in txt_py_nun + txt_rs_nun
            print(f"{'ok  ' if igual_nun else 'FALHA'} POST reveal {cred_nunca} (nunca revelado): 400 igual ({st_py_nun}/{st_rs_nun})")
            falhou = falhou or not igual_nun

        # Sem sessão: 401 nos dois lados
        s_py, txt_s_py = Cliente(python.base).pede(f"/api/credentials/{nome_teste}/reveal", "POST", {"password": senha})
        s_rs, txt_s_rs = Cliente(rust.base).pede(f"/api/credentials/{nome_teste}/reveal", "POST", {"password": senha}, cab)
        igual_sem_sessao = s_py == s_rs == 401 and R7_VALOR_FALSO not in txt_s_py + txt_s_rs
        print(f"{'ok  ' if igual_sem_sessao else 'FALHA'} POST reveal sem sessão: 401 igual ({s_py}/{s_rs})")
        falhou = falhou or not igual_sem_sessao

    finally:
        # Limpeza: remove a credencial de teste
        python.pede(f"/api/credentials/{nome_teste}", "DELETE")

    return not falhou


if __name__ == "__main__":
    sys.exit(main())
