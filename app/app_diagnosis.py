"""Diagnóstico de um app que não responde: junta Docker, log, porta, Traefik, recursos e vizinhos do Compose.

Só lê. Não reinicia, não reaplica e não atualiza nada: cada achado traz severidade, a fonte da
evidência e ações em ordem de risco (ver primeiro, agir depois; destrutivo pede confirmação na tela).
Dividido em duas partes: `gather` lê o Docker e a rede; `diagnose` só decide, sem E/S, e é o que os testes cobrem.
Dado que não foi lido não vira achado: sem leitura, o campo fica vazio e a tela diz que não há leitura.
"""

from __future__ import annotations
import re
import socket
from typing import Optional

import app_problems
import docker

PORT_TIMEOUT = 1.0
RESTART_LOOP = 3
MEMORY_PRESSURE = 90.0  # % do limite do container
CPU_PRESSURE = 90.0  # % do servidor inteiro numa leitura
LOG_TAIL = 300
ERROR_LINE = re.compile(r"(error|fatal|exception|traceback|panic|failed|denied|refused)", re.IGNORECASE)
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def _rule_domains(labels: dict) -> bool:
    """Há rota com domínio nos rótulos do container. Rótulo sem domínio (Host(`komodo.`)) não conta."""
    for key, value in (labels or {}).items():
        if key.startswith("traefik.http.routers.") and key.endswith(".rule") and "Host(`" in str(value):
            if not str(value).split("Host(`", 1)[1].split("`", 1)[0].endswith("."):
                return True
    return False


def probe_port(attrs: dict, networks: dict) -> Optional[bool]:
    """Porta interna do container aceita conexão a partir do painel?

    True: alguma rede respondeu. False: a rede respondeu com recusa, ou seja, nada escuta a porta.
    None: o painel não alcança o container daqui, então não dá para afirmar nada.
    """
    ports = sorted(int(p.split("/")[0]) for p in ((attrs.get("Config") or {}).get("ExposedPorts") or {}) if p.endswith("/tcp"))
    if not ports:
        return None
    refused = False
    for net in (networks or {}).values():
        ip = (net or {}).get("IPAddress")
        if not ip:
            continue
        try:
            with socket.create_connection((ip, ports[0]), timeout=PORT_TIMEOUT):
                return True
        except ConnectionRefusedError:
            refused = True
        except OSError:
            continue
    return False if refused else None


def _last_error_line(logs: str) -> str:
    """Última linha do log que parece erro, sem códigos de cor e com teto de tamanho. Vazia se nenhuma."""
    found = ""
    for line in (logs or "").splitlines():
        clean = ANSI.sub("", line).strip()
        if clean and ERROR_LINE.search(clean):
            found = clean
    return found[:300]


def _resources(c, attrs: dict) -> Optional[dict]:
    """CPU e memória numa leitura do Docker, com os limites configurados. None sem leitura."""
    try:
        stats = c.stats(stream=False)
    except Exception:
        return None
    cpu, before = stats.get("cpu_stats") or {}, stats.get("precpu_stats") or {}
    used = (cpu.get("cpu_usage") or {}).get("total_usage", 0) - (before.get("cpu_usage") or {}).get("total_usage", 0)
    total = cpu.get("system_cpu_usage", 0) - before.get("system_cpu_usage", 0)
    memory = stats.get("memory_stats") or {}
    detail = memory.get("stats") or {}
    cache = detail.get("inactive_file", detail.get("total_inactive_file", 0))
    mem_used = max(int(memory.get("usage") or 0) - int(cache or 0), 0)
    host = attrs.get("HostConfig") or {}
    mem_limit = int(host.get("Memory") or 0) or None
    if not mem_limit:
        raw = int(memory.get("limit") or 0)
        mem_limit = raw if 0 < raw < 2**62 else None
    return {
        "cpu_percent": round(100 * used / total, 1) if total > 0 and used > 0 else 0.0,
        "memory_bytes": mem_used,
        "memory_limit_bytes": mem_limit,
        "memory_percent": round(100 * mem_used / mem_limit, 1) if mem_limit else None,
        "cpu_limit": round(int(host.get("NanoCpus") or 0) / 1e9, 2) or None,
    }


def _siblings(client, c) -> list[dict]:
    """Outros containers do mesmo projeto Compose: é deles que o app costuma depender."""
    project = (c.labels or {}).get("com.docker.compose.project")
    if not project:
        return []
    try:
        found = client.containers.list(all=True, filters={"label": f"com.docker.compose.project={project}"})
    except Exception:
        return []
    out = []
    for other in found:
        if other.name == c.name:
            continue
        out.append({
            "name": other.name,
            "service": (other.labels or {}).get("com.docker.compose.service") or other.name,
            "status": other.status,
        })
    return sorted(out, key=lambda s: s["service"])


def gather(client, name: str, routes: list[dict], update_available: bool) -> dict:
    """Fatos sobre o app, lidos do Docker e da lista de rotas do Traefik. Um container sem nome exato vira exists False."""
    facts = {"name": name, "exists": False, "update_available": update_available, "expects_route": False,
             "route": None, "status": "", "health": None, "exit_code": None, "restart_count": 0,
             "finished": False, "port_open": None, "image": None, "image_version": None, "oom_killed": False,
             "mounts": [], "networks": None, "ports": [], "resources": None, "dependencies": [],
             "log_problems": [], "last_error": ""}
    try:
        c = client.containers.get(name)
    except docker.errors.NotFound:
        c = None
    if c is not None:
        attrs = c.attrs
        state = attrs.get("State") or {}
        config = attrs.get("Config") or {}
        policy = ((attrs.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name")
        labels = c.labels or {}
        networks = (attrs.get("NetworkSettings") or {}).get("Networks") or {}
        facts.update(
            exists=True,
            status=c.status,
            health=(state.get("Health") or {}).get("Status"),
            exit_code=state.get("ExitCode"),
            restart_count=int(attrs.get("RestartCount") or 0),
            finished=c.status == "exited" and state.get("ExitCode") == 0 and policy not in ("always", "unless-stopped"),
            expects_route=_rule_domains(labels),
            image=config.get("Image"),
            image_version=labels.get("org.opencontainers.image.version"),
            oom_killed=bool(state.get("OOMKilled")),
            mounts=[{"type": m.get("Type"), "source": m.get("Name") or m.get("Source"),
                     "destination": m.get("Destination"), "rw": bool(m.get("RW"))}
                    for m in (attrs.get("Mounts") or [])],
            networks=[{"name": net_name, "ip": (net or {}).get("IPAddress") or None}
                      for net_name, net in sorted(networks.items())],
            ports=sorted((config.get("ExposedPorts") or {}).keys()),
            dependencies=_siblings(client, c),
        )
        try:
            logs = c.logs(tail=LOG_TAIL).decode("utf-8", "replace")
        except Exception:
            logs = ""
        facts["last_error"] = _last_error_line(logs)
        # Guia genérico do app_problems só entra quando nada mais explica; aqui vale o erro conhecido.
        facts["log_problems"] = [p for p in app_problems.diagnose(logs, c.status) if p["id"] != "desconhecido"]
        if c.status == "running":
            facts["port_open"] = probe_port(attrs, networks)
            facts["resources"] = _resources(c, attrs)
    for r in routes or []:
        if r.get("name") == name:
            facts["route"] = {"found": True, "ok": bool(r.get("ok")), "code": int(r.get("http_code") or 0)}
            break
    return facts


# Ações por achado, da menos arriscada para a mais: ver (aba), agir (API), recriar/atualizar (confirma).
# kind navigate: target é a aba do painel do app ou a tela (loja-formulario, loja-yaml).
# kind api: action é start/restart/unpause em /api/apps/{nome}/action. risk: safe, medium, destructive.
def _nav(target: str, label: str) -> dict:
    return {"kind": "navigate", "target": target, "label": label, "risk": "safe", "confirm": False}


def _api(action: str, label: str, risk: str = "medium") -> dict:
    return {"kind": "api", "action": action, "label": label, "risk": risk, "confirm": risk != "safe"}


LOGS = _nav("logs", "Ver logs")
GENERAL = _nav("geral", "Abrir a aba Geral")
RECREATE = {"kind": "navigate", "target": "geral", "label": "Recriar pela aba Geral", "risk": "destructive", "confirm": True}

ACTIONS = {
    "missing": [RECREATE, _nav("loja", "Instalar pela Loja")],
    "stopped": [LOGS, _api("start", "Iniciar o app")],
    "never_started": [LOGS, _api("start", "Iniciar o app")],
    "paused": [_api("unpause", "Retomar o app")],
    "restart_loop": [LOGS, _nav("yaml", "Conferir o YAML"), _api("restart", "Reiniciar mesmo assim", "destructive")],
    "unhealthy": [LOGS, _api("restart", "Reiniciar o app", "destructive")],
    "port_closed": [LOGS, _api("restart", "Reiniciar o app", "destructive")],
    "route_missing": [RECREATE],
    "route_unreachable": [LOGS, _nav("acesso", "Conferir o acesso"), _api("restart", "Reiniciar o app", "destructive")],
    "route_404": [RECREATE],
    "route_error": [LOGS, _nav("acesso", "Conferir o acesso")],
    "oom": [LOGS, _nav("yaml", "Ajustar memória no YAML"), _api("start", "Iniciar de novo")],
    "memory_pressure": [_nav("graficos", "Ver gráficos"), _nav("yaml", "Ajustar memória no YAML")],
    "cpu_pressure": [_nav("graficos", "Ver gráficos"), LOGS],
    "no_network": [RECREATE],
    "dependency_down": [LOGS, _api("start", "Iniciar os containers do app")],
    "volume_readonly": [_nav("yaml", "Conferir volumes no YAML"), RECREATE],
    "update": [_nav("atualizar", "Atualizar o app")],
}
STEP_ACTIONS = {
    "logs": LOGS,
    "formulario": _nav("configuracao", "Corrigir na Configuração"),
    "yaml": _nav("yaml", "Corrigir no YAML"),
    "recriar": RECREATE,
}
SEVERITY = {"missing": "critical", "stopped": "high", "restart_loop": "critical", "oom": "critical",
            "never_started": "high", "paused": "medium", "unhealthy": "high", "port_closed": "high",
            "route_missing": "high", "route_unreachable": "high", "route_404": "medium", "route_error": "medium",
            "no_network": "high", "dependency_down": "high", "volume_readonly": "medium",
            "memory_pressure": "medium", "cpu_pressure": "medium", "update": "info"}
SOURCE = {"route_missing": "traefik", "route_unreachable": "traefik", "route_404": "traefik",
          "route_error": "traefik", "update": "registry", "memory_pressure": "stats", "cpu_pressure": "stats",
          "dependency_down": "compose"}


def _cause(id_: str, title: str, evidence: str, action: str, level: str = "problem",
           source: Optional[str] = None, actions: Optional[list] = None) -> dict:
    return {"id": id_, "title": title, "evidence": evidence, "action": action, "level": level,
            "severity": SEVERITY.get(id_, "high" if level == "problem" else "info"),
            "source": source or SOURCE.get(id_, "docker"),
            "actions": actions if actions is not None else ACTIONS.get(id_, [LOGS])}


def diagnose(facts: dict) -> dict:
    """Achados, do mais grave para o menos. state: ok, attention (só aviso) ou problem."""
    causes: list[dict] = []
    status = facts.get("status") or ""
    restarts = facts.get("restart_count") or 0

    if not facts.get("exists"):
        causes.append(_cause("missing", "Container não existe",
                             "O Docker não tem nenhum container com este nome.",
                             "Reaplicar o app pela aba Geral: recria o container a partir do Git. Se ele nunca foi publicado, instale de novo pela Loja."))
    elif facts.get("finished"):
        pass  # Tarefa que já terminou: parado é o esperado.
    elif status in ("exited", "dead"):
        code = facts.get("exit_code")
        causes.append(_cause("stopped", "App parado",
                             f"O container está {'com falha' if status == 'dead' else 'parado'}"
                             + (f" e saiu com código {code}." if code is not None else "."),
                             "Iniciar pela aba Geral. Se parar de novo, o motivo está nos logs."))
    elif status == "created":
        causes.append(_cause("never_started", "Criado, mas nunca iniciado",
                             "O container foi criado e não chegou a rodar.",
                             "Iniciar pela aba Geral. Se não subir, veja os logs."))
    elif status == "paused":
        causes.append(_cause("paused", "Pausado", "O container está pausado, então não responde.", "Retomar pela aba Geral."))
    elif status == "restarting" or restarts >= RESTART_LOOP:
        causes.append(_cause("restart_loop", "Reiniciando sem parar",
                             f"O Docker já reiniciou o container {restarts} vez(es). O processo cai logo depois de subir.",
                             "Ver os logs: quase sempre é variável faltando, dado com formato errado ou porta em uso. Reiniciar só não resolve."))

    if facts.get("oom_killed"):
        causes.append(_cause("oom", "Encerrado por falta de memória",
                             "O Docker marca o container como morto por falta de memória (OOMKilled).",
                             "Liberar memória no servidor ou ajustar o limite do app no YAML, depois iniciar de novo."))

    running = status == "running"
    if running and facts.get("health") == "unhealthy":
        causes.append(_cause("unhealthy", "Teste de saúde falhando",
                             "O container está rodando, mas o teste de saúde da imagem falha.",
                             "Ver os logs. Se o app abre no navegador, o teste da imagem pode estar errado: reiniciar pode devolver o estado sem resolver a causa."))
    if running and facts.get("port_open") is False:
        causes.append(_cause("port_closed", "Porta não responde",
                             "O container roda, mas a porta do app recusa conexão. Nada escuta nela.",
                             "Reiniciar o app. Se continuar, o processo travou ou escuta em outra porta: confira os logs."))
    if running and facts.get("networks") == []:
        causes.append(_cause("no_network", "Sem rede",
                             "O container roda, mas não está ligado a nenhuma rede do Docker.",
                             "Recriar o app pela aba Geral: a rede é refeita a partir do Git."))

    down = [d for d in (facts.get("dependencies") or []) if d.get("status") not in ("running",)]
    if down and not facts.get("finished"):
        names = ", ".join(f"{d['service']} ({d['status']})" for d in down)
        causes.append(_cause("dependency_down", "Container do mesmo app parado",
                             f"No mesmo projeto Compose: {names}. O app pode depender dele (banco, fila, cache).",
                             "Iniciar os containers do app. Se o vizinho cair de novo, o log dele diz o motivo."))

    for problem in facts.get("log_problems") or []:
        steps = problem.get("passos") or []
        actions = [STEP_ACTIONS[s["onde"]] for s in steps if s.get("onde") in STEP_ACTIONS] or [LOGS]
        # Ver antes de agir: logs primeiro, destrutivo por último, sem repetir ação.
        actions = sorted({(a["kind"], a.get("target") or a.get("action")): a for a in [LOGS, *actions]}.values(),
                         key=lambda a: {"safe": 0, "medium": 1, "destructive": 2}[a["risk"]])
        evidence = problem.get("explicacao", "")
        if facts.get("last_error"):
            evidence += f" Último erro no log: {facts['last_error']}"
        causes.append(_cause(f"log_{problem['id']}", problem.get("titulo", "Erro no log"), evidence,
                             " ".join(s.get("texto", "") for s in steps), source="log", actions=actions))

    route = facts.get("route")
    if facts.get("expects_route") and running:
        if route is None:
            causes.append(_cause("route_missing", "Rota do Traefik ausente",
                                 "O app tem endereço com domínio, mas o Traefik não tem rota para ele.",
                                 "Reaplicar o app pela aba Geral: a rota é recriada a partir do Git."))
        elif not route["ok"]:
            code = route["code"]
            if code in (502, 503, 504) or code == 0:
                detail = "não há resposta" if code == 0 else f"o Traefik devolve {code}"
                causes.append(_cause("route_unreachable", "Endereço com domínio não responde",
                                     f"A rota existe, mas {detail}. O Traefik não consegue falar com o app.",
                                     "Reiniciar o app e conferir a porta interna. Se o app só abre em HTTPS, a rota precisa falar HTTPS com ele."))
            elif code == 404:
                causes.append(_cause("route_404", "Rota sem resposta do app",
                                     "O Traefik acha a rota, mas responde 404.",
                                     "Reaplicar o app pela aba Geral para refazer a rota a partir do Git."))
            else:
                causes.append(_cause("route_error", "Endereço com domínio devolve erro",
                                     f"Resposta {code}.",
                                     "Ver os logs do app. Se o erro veio de um proxy na frente, confira o acesso pela aba Acesso."))

    resources = facts.get("resources") or {}
    if running and (resources.get("memory_percent") or 0) >= MEMORY_PRESSURE:
        causes.append(_cause("memory_pressure", "Memória perto do limite",
                             f"O container usa {resources['memory_percent']}% do limite de memória dele.",
                             "Ver os gráficos e, se for constante, subir o limite no YAML ou reduzir o uso do app.",
                             level="attention"))
    if running and (resources.get("cpu_percent") or 0) >= CPU_PRESSURE:
        causes.append(_cause("cpu_pressure", "CPU muito alta",
                             f"Numa leitura, o container usou {resources['cpu_percent']}% da CPU do servidor.",
                             "Ver os gráficos: pico passageiro é normal; constante pede limite ou investigação no log.",
                             level="attention"))

    if facts.get("update_available"):
        causes.append(_cause("update", "Versão nova disponível",
                             "A imagem em uso tem versão mais nova no registro.",
                             "Atualizar pela aba Atualização: faz backup antes e volta sozinho se o app não abrir.", level="info"))

    if any(c["level"] == "problem" for c in causes):
        state = "problem"
    elif causes:
        state = "attention"
    else:
        state = "ok"
    summary = {k: facts.get(k) for k in ("exists", "status", "health", "exit_code", "restart_count",
                                         "image", "image_version", "oom_killed", "mounts", "networks",
                                         "ports", "resources", "dependencies", "last_error")}
    return {"app": facts.get("name", ""), "state": state, "causes": causes, "facts": summary}
