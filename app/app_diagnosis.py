"""Diagnóstico de um app que não responde: junta o que o Docker, a porta e o Traefik dizem e aponta a causa provável.

Só lê. Não reinicia, não reaplica e não atualiza nada: cada causa traz a ação que a pessoa pode tomar pelo painel.
Dividido em duas partes: `gather` lê o Docker e a rede; `diagnose` só decide, sem E/S, e é o que os testes cobrem.
"""

import socket
from typing import Optional

import docker

PORT_TIMEOUT = 1.0
RESTART_LOOP = 3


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


def gather(client, name: str, routes: list[dict], update_available: bool) -> dict:
    """Fatos sobre o app, lidos do Docker e da lista de rotas do Traefik. Um container sem nome exato vira exists False."""
    facts = {"name": name, "exists": False, "update_available": update_available, "expects_route": False,
             "route": None, "status": "", "health": None, "exit_code": None, "restart_count": 0,
             "finished": False, "port_open": None}
    try:
        c = client.containers.get(name)
    except docker.errors.NotFound:
        c = None
    if c is not None:
        attrs = c.attrs
        state = attrs.get("State") or {}
        policy = ((attrs.get("HostConfig") or {}).get("RestartPolicy") or {}).get("Name")
        facts.update(
            exists=True,
            status=c.status,
            health=(state.get("Health") or {}).get("Status"),
            exit_code=state.get("ExitCode"),
            restart_count=int(attrs.get("RestartCount") or 0),
            # Tarefa de uma vez só (migração): terminou com sucesso e não reinicia sozinha.
            finished=c.status == "exited" and state.get("ExitCode") == 0 and policy not in ("always", "unless-stopped"),
            expects_route=_rule_domains(c.labels),
        )
        if c.status == "running":
            facts["port_open"] = probe_port(attrs, (attrs.get("NetworkSettings") or {}).get("Networks"))
    for r in routes or []:
        if r.get("name") == name:
            facts["route"] = {"found": True, "ok": bool(r.get("ok")), "code": int(r.get("http_code") or 0)}
            break
    return facts


def _cause(id_: str, title: str, evidence: str, action: str, level: str = "problem") -> dict:
    return {"id": id_, "title": title, "evidence": evidence, "action": action, "level": level}


def diagnose(facts: dict) -> dict:
    """Causas prováveis, da mais grave para a menos. state: ok, attention (só aviso) ou problem."""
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
        causes.append(_cause("paused", "Pausado", "O container está pausado, então não responde.", "Iniciar pela aba Geral."))
    elif status == "restarting" or restarts >= RESTART_LOOP:
        causes.append(_cause("restart_loop", "Reiniciando sem parar",
                             f"O Docker já reiniciou o container {restarts} vez(es). O processo cai logo depois de subir.",
                             "Ver os logs: quase sempre é variável faltando, dado com formato errado ou porta em uso. Reiniciar só não resolve."))

    running = status == "running"
    if running and facts.get("health") == "unhealthy":
        causes.append(_cause("unhealthy", "Teste de saúde falhando",
                             "O container está rodando, mas o teste de saúde da imagem falha.",
                             "Ver os logs. Se o app abre no navegador, o teste da imagem pode estar errado: reiniciar pode devolver o estado sem resolver a causa."))
    if running and facts.get("port_open") is False:
        causes.append(_cause("port_closed", "Porta não responde",
                             "O container roda, mas a porta do app recusa conexão. Nada escuta nela.",
                             "Reiniciar o app. Se continuar, o processo travou ou escuta em outra porta: confira os logs."))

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
    return {"app": facts.get("name", ""), "state": state, "causes": causes}
