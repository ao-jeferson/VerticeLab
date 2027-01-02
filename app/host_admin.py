"""Administração do host pelo painel: um conjunto fechado de ações, cada uma com comando fixo.

O comando roda num container auxiliar (host_helper) que entra nos namespaces do PID 1 do
host, ou seja, como root no servidor. Por isso nada vindo da tela vira texto de shell: os
valores são validados aqui e passados como argumento ($1).
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import re
import threading
import time
from pathlib import Path

import docker
import requests

import host_helper
import host_info

AUDIT_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "host-audit.jsonl"
ENTER_HOST = ["nsenter", "-t", "1", "-m", "-u", "-i", "-n", "--"]
UPDATE_UNIT = "verticelab-update"

HOSTNAME_RE = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
TIMEZONE_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+-]*(/[A-Za-z0-9_+-]+){0,2}")

STATE_SCRIPT = f"""
echo "hostname=$(hostnamectl --static)"
echo "timezone=$(timedatectl show -p Timezone --value)"
echo "os=$(. /etc/os-release; echo "$PRETTY_NAME")"
echo "kernel=$(uname -r)"
newest=$(ls /boot/vmlinuz-* 2>/dev/null | sort -V | tail -n 1)
if [ -e /run/reboot-required ] || {{ [ -n "$newest" ] && [ "${{newest#/boot/vmlinuz-}}" != "$(uname -r)" ]; }}; then
  echo "reboot_required=1"
fi
echo "update_active=$(systemctl show {UPDATE_UNIT} -p ActiveState --value)"
echo "update_sub=$(systemctl show {UPDATE_UNIT} -p SubState --value)"
if command -v apt-get >/dev/null; then
  echo "apt=1"
  echo "checked_at=$(stat -c %Y /var/lib/apt/lists 2>/dev/null)"
  eval "$(apt-config shell AUTO APT::Periodic::Unattended-Upgrade PERIODIC APT::Periodic::Enable)"
  if command -v unattended-upgrade >/dev/null && [ "${{AUTO:-0}}" != 0 ] && [ "${{PERIODIC:-1}}" != 0 ] \\
    && systemctl is-enabled -q apt-daily-upgrade.timer; then echo "auto=1"; fi
  LC_ALL=C apt-get -s upgrade --with-new-pkgs 2>/dev/null | sed -n 's/^Inst \\([^ ]*\\).*/package=\\1/p'
fi
journalctl -u {UPDATE_UNIT} -n 15 -o cat --no-pager 2>/dev/null | sed 's/^/log=/'
exit 0
"""

HOSTNAME_SCRIPT = r"""
set -e
old=$(hostnamectl --static)
hostnamectl set-hostname "$1"
# Sem o nome novo no /etc/hosts, o sudo demora e avisa que não resolve o host.
tmp=$(mktemp)
awk -v o="$old" -v n="$1" '
  $1 == "127.0.1.1" { found = 1; for (i = 2; i <= NF; i++) { if ($i == o) $i = n; else if (index($i, o ".") == 1) $i = n substr($i, length(o) + 1) } }
  { print }
  END { if (!found) print "127.0.1.1\t" n }
' /etc/hosts > "$tmp"
cat "$tmp" > /etc/hosts
rm -f "$tmp"
"""

# A data da pasta marca a última busca: o apt não a altera quando nada mudou.
CHECK_SCRIPT = "apt-get -o DPkg::Lock::Timeout=60 update && touch /var/lib/apt/lists"

# Roda como serviço do systemd: atualizar o Docker reinicia os containers, e o apt não
# pode morrer junto com o auxiliar no meio da instalação.
# "$1" é sempre uma das constantes abaixo.
UNIT_SCRIPT = f"""
case "$(systemctl show {UPDATE_UNIT} -p SubState --value)" in
  running|start*) echo "Já existe uma atualização em andamento." >&2; exit 75;;
esac
systemctl stop {UPDATE_UNIT}.service 2>/dev/null
systemctl reset-failed {UPDATE_UNIT}.service 2>/dev/null
exec systemd-run --unit={UPDATE_UNIT} --description="VerticeLab: atualizações" --remain-after-exit \\
  --setenv=DEBIAN_FRONTEND=noninteractive --setenv=NEEDRESTART_SUSPEND=1 sh -c "$1"
"""
APT_UPDATE = "apt-get -o DPkg::Lock::Timeout=300 update && touch /var/lib/apt/lists"
INSTALL_COMMAND = (
    f"{APT_UPDATE} && exec apt-get -y -o DPkg::Lock::Timeout=300"
    " -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade --with-new-pkgs"
)

# O apt lê por ordem alfabética: "zz" faz este arquivo valer sobre os demais.
AUTO_FILE = "/etc/apt/apt.conf.d/zz-verticelab-auto-upgrades"
AUTO_ON_COMMAND = f"""
set -e
if ! command -v unattended-upgrade >/dev/null; then
  {APT_UPDATE}
  apt-get -y -o DPkg::Lock::Timeout=300 install unattended-upgrades
fi
printf 'APT::Periodic::Enable "1";\\nAPT::Periodic::Update-Package-Lists "1";\\nAPT::Periodic::Unattended-Upgrade "1";\\n' > {AUTO_FILE}
systemctl enable --now apt-daily.timer apt-daily-upgrade.timer
echo "Atualizações automáticas ligadas."
"""
AUTO_OFF_SCRIPT = f"""printf 'APT::Periodic::Unattended-Upgrade "0";\\n' > {AUTO_FILE}"""

TIMEZONE_SCRIPT = """
if [ ! -f "/usr/share/zoneinfo/$1" ]; then
  echo "Este fuso não existe no servidor. Exemplo: America/Sao_Paulo." >&2; exit 64
fi
exec timedatectl set-timezone "$1"
"""

# O atraso deixa a resposta chegar ao navegador antes de o host parar.
POWER_SCRIPT = f"""
case "$(systemctl show {UPDATE_UNIT} -p SubState --value)" in
  running|start*) echo "Há uma atualização em andamento. Espere terminar." >&2; exit 75;;
esac
exec systemd-run --on-active=5 --timer-property=AccuracySec=1s systemctl "$1"
"""

POWER_VERBS = {"restart": "reboot", "shutdown": "poweroff"}

_LOCK = threading.Lock()


class HostError(Exception):
    """Falha explicável ao usuário. status é o código HTTP: 502 falhou, 409 ocupado, 400 valor inválido."""

    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


# Códigos de saída que os scripts deste módulo usam para recusar um pedido.
EXIT_STATUS = {64: 400, 75: 409}


def _on_host(script: str, *args: str, timeout: float = 30) -> str:
    try:
        result = host_helper.run(
            [*ENTER_HOST, "sh", "-c", script, "sh", *args], timeout=timeout, pid_mode="host", privileged=True
        )
    except TimeoutError:
        raise HostError("O servidor não respondeu a tempo.")
    except docker.errors.DockerException as exc:
        print(f"[host] auxiliar não iniciou: {exc}", flush=True)
        raise HostError("Não foi possível acessar o servidor pelo Docker. Veja os logs do verticelab-ui.")
    if result.code != 0:
        print(f"[host] código {result.code}: {result.stderr.strip()}", flush=True)
        lines = result.stderr.strip().splitlines()
        raise HostError(lines[-1] if lines else f"O comando terminou com código {result.code}.", status=EXIT_STATUS.get(result.code, 502))
    return result.stdout


# Quem quiser acompanhar as ações recebe cada registro. Definido pelo main.py.
on_record = None


def record(actor: str, action: str, status: str) -> None:
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "actor": actor, "action": action, "status": status}
    line = json.dumps(entry, ensure_ascii=False)
    try:
        AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
        with AUDIT_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError as exc:
        # Com o disco cheio, a limpeza é a saída e não pode parar aqui: o registro fica no log do container.
        print(f"[host] registro não gravado ({exc}): {line}", flush=True)
    if on_record:
        on_record(entry)


def audit(limit: int = 30) -> list[dict]:
    try:
        lines = AUDIT_FILE.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    entries = []
    for line in reversed(lines):
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue  # Linha cortada quando o disco encheu.
        if len(entries) == limit:
            break
    return entries


def _recorded(actor: str, action: str, fn) -> str:
    """Registra o pedido antes de executar: sem registro, a ação não acontece. fn pode devolver um resumo."""
    if not _LOCK.acquire(blocking=False):
        raise HostError("Outra ação no servidor está em andamento.", status=409)
    try:
        record(actor, action, "pedido")
        try:
            summary = fn() or ""
        except HostError as exc:
            record(actor, action, f"falhou: {exc}")
            raise
        record(actor, action, f"aceito: {summary}" if summary else "aceito")
        return summary
    finally:
        _LOCK.release()


def _act(actor: str, action: str, script: str, *args: str, timeout: float = 30) -> None:
    def run() -> None:
        _on_host(script, *args, timeout=timeout)

    _recorded(actor, action, run)


def state() -> dict:
    fields: dict[str, list[str]] = {}
    for line in _on_host(STATE_SCRIPT).splitlines():
        key, sep, value = line.partition("=")
        if sep:
            fields.setdefault(key, []).append(value)

    def one(key: str) -> str:
        return fields.get(key, [""])[0]

    # Com --remain-after-exit, o serviço que terminou bem fica active/exited.
    active = one("update_active")
    if active == "failed":
        update = "failed"
    elif active == "active" and one("update_sub") == "exited":
        update = "done"
    else:
        update = "idle" if active in ("", "inactive") else "running"
    return {
        "hostname": one("hostname"),
        "timezone": one("timezone"),
        "os": one("os"),
        "kernel": one("kernel"),
        "reboot_required": one("reboot_required") == "1",
        "updates": {
            "supported": one("apt") == "1",
            "checked_at": int(one("checked_at") or 0) or None,
            "packages": fields.get("package", []),
            "automatic": one("auto") == "1",
            "state": update,
            "log": fields.get("log", []) if update != "idle" else [],
        },
    }


def set_hostname(actor: str, name: str) -> None:
    if not HOSTNAME_RE.fullmatch(name):
        raise ValueError("Use de 1 a 63 letras minúsculas, números ou traço, sem começar nem terminar com traço.")
    _act(actor, f"nome do servidor: {name}", HOSTNAME_SCRIPT, name)
    host_info._hostname = (0.0, "")  # O painel guarda o nome por 60 s.


def set_timezone(actor: str, zone: str) -> None:
    if not TIMEZONE_RE.fullmatch(zone):
        raise ValueError("Fuso horário inválido. Exemplo: America/Sao_Paulo.")
    _act(actor, f"fuso horário: {zone}", TIMEZONE_SCRIPT, zone)


def check_updates(actor: str) -> None:
    _act(actor, "buscar atualizações", CHECK_SCRIPT, timeout=180)


def install_updates(actor: str) -> None:
    _act(actor, "instalar atualizações", UNIT_SCRIPT, INSTALL_COMMAND)


def set_auto_updates(actor: str, enabled: bool) -> None:
    if enabled:
        _act(actor, "ligar atualizações automáticas", UNIT_SCRIPT, AUTO_ON_COMMAND)
    else:
        _act(actor, "desligar atualizações automáticas", AUTO_OFF_SCRIPT)


def power(actor: str, action: str) -> None:
    if action not in POWER_VERBS:
        raise ValueError("Ação inválida.")
    _act(actor, "reiniciar o servidor" if action == "restart" else "desligar o servidor", POWER_SCRIPT, POWER_VERBS[action])


# ---------- Espaço do Docker ----------
# Só imagens e cache de build. Volumes e containers, mesmo parados, nunca são removidos aqui.

def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1000
    return f"{size:.1f} GB".replace(".", ",")


def docker_usage() -> dict:
    try:
        api = docker.from_env(timeout=120).api
        # O df() do SDK também soma os volumes, o que lê o disco inteiro deles.
        usage = api._result(api._get(api._url("/system/df"), params=[("type", "image"), ("type", "build-cache")]), True)
    except (docker.errors.DockerException, requests.exceptions.RequestException) as exc:
        print(f"[host] espaço do Docker: {exc}", flush=True)
        raise HostError("Não foi possível ler o espaço usado pelo Docker.")
    # SharedSize é -1 quando o Docker não calcula: aí o tamanho pode contar camadas em dobro.
    unused = [i for i in usage.get("Images") or [] if i.get("Containers", 0) == 0]
    cache = [c for c in usage.get("BuildCache") or [] if not c.get("InUse")]

    def own(image: dict) -> int:
        return max(image.get("Size", 0) - max(image.get("SharedSize", 0), 0), 0)

    def dangling(image: dict) -> bool:
        return not [t for t in image.get("RepoTags") or [] if t != "<none>:<none>"]

    return {
        "total": usage.get("LayersSize") or 0,
        "leftovers": {
            "count": sum(dangling(i) for i in unused),
            "size": sum(own(i) for i in unused if dangling(i)),
        },
        "unused": sorted(
            ({"name": i["RepoTags"][0], "size": own(i)} for i in unused if not dangling(i)),
            key=lambda item: -item["size"],
        ),
        "cache": sum(c.get("Size", 0) for c in cache if not c.get("Shared")),
    }


def clean_docker(actor: str, unused_images: bool) -> str:
    def run() -> str:
        try:
            client = docker.from_env(timeout=600)
            # dangling=False remove também as imagens com nome que nenhum container usa.
            freed = client.images.prune(filters={"dangling": not unused_images}).get("SpaceReclaimed") or 0
            freed += client.api.prune_builds(all=True).get("SpaceReclaimed") or 0
        except (docker.errors.DockerException, requests.exceptions.RequestException) as exc:
            print(f"[host] limpeza do Docker: {exc}", flush=True)
            raise HostError("A limpeza do Docker falhou ou ficou pela metade. Veja os logs do verticelab-ui.")
        return f"{human_size(freed)} liberados"

    what = "limpar cache e imagens sem uso do Docker" if unused_images else "limpar cache e imagens sem nome do Docker"
    return _recorded(actor, what, run)


# ---------- Serviços e logs do sistema ----------

UNIT_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_@.:\\-]{0,200}\.service")
# Reiniciar estes derruba o painel, a rede ou a sessão de quem está no servidor.
NO_RESTART = (
    "docker.", "containerd.", "dbus", "systemd-", "networking.", "NetworkManager", "wpa_supplicant",
    "ifup@", "getty@", "serial-getty@", "console-getty.", "user@", f"{UPDATE_UNIT}.",
)

# Serviços em execução ou com falha, mais os timers com falha: um timer parado some sem aviso se não estiver aqui.
SERVICES_SCRIPT = """
LC_ALL=C systemctl list-units --type=service --state=running,failed --plain --no-legend --no-pager
LC_ALL=C systemctl list-units --type=timer --state=failed --plain --no-legend --no-pager
exit 0
"""
LOGS_SCRIPT = 'exec journalctl -o short-iso --no-pager -n 200 "$@"'


def services() -> list[dict]:
    items = []
    for line in _on_host(SERVICES_SCRIPT).splitlines():
        fields = line.split(None, 4)
        if len(fields) >= 4:
            items.append({
                "name": fields[0],
                "state": fields[2],
                "description": fields[4] if len(fields) > 4 else "",
                # Só serviços podem ser reiniciados pelo painel; timers com falha ficam para ver os logs.
                "restartable": fields[0].endswith(".service") and not fields[0].startswith(NO_RESTART),
            })
    return sorted(items, key=lambda i: (i["state"] != "failed", i["name"].lower()))


def logs(unit: str, errors_only: bool) -> list[str]:
    args = []
    if unit:
        if not UNIT_RE.fullmatch(unit):
            raise ValueError("Serviço inválido.")
        args.append(f"--unit={unit}")
    if errors_only:
        args.append("--priority=err")
    return _on_host(LOGS_SCRIPT, *args).splitlines()


def restart_service(actor: str, unit: str) -> None:
    # A lista traz os nomes reais: um apelido não serve para contornar NO_RESTART.
    if not any(s["name"] == unit and s["restartable"] for s in services()):
        raise ValueError("Este serviço não pode ser reiniciado pelo painel.")
    _act(actor, f"reiniciar o serviço {unit}", 'exec systemctl restart -- "$1"', unit, timeout=120)


# ---------- Limpeza de disco ----------
# Ações fixas que só apagam cache, logs antigos e temporários. Volumes, containers e dados de
# apps nunca entram aqui. A pré-visualização só lê; a execução pede a senha do administrador
# e é registrada antes de começar. Nenhum valor vindo da tela entra nos scripts.

JOURNAL_DAYS = 14
TMP_DAYS = 10
TMP_FIND = (
    f"find /tmp /var/tmp -xdev -type f -mtime +{TMP_DAYS} -atime +{TMP_DAYS} -not -path '*/systemd-private-*'"
)
JOURNAL_FIND = f"find /var/log/journal -type f -name '*@*.journal*' -mtime +{JOURNAL_DAYS}"
APT_FIND = "find /var/cache/apt/archives -maxdepth 1 -name '*.deb'"
SUM_BYTES = """awk '{ s += $1; n++ } END { print "bytes=" s + 0; print "count=" n + 0 }'"""
SUM_SIZE = "awk '{ s += $1 } END { print s + 0 }'"

CLEANUPS = {
    "journal": (
        "Logs antigos do sistema",
        f"Logs do systemd com mais de {JOURNAL_DAYS} dias. Logs dos containers e dos apps não entram.",
    ),
    "apt": (
        "Cache de pacotes do apt",
        "Pacotes baixados para instalação que já foram instalados. Não remove programa algum.",
    ),
    "tmp": (
        "Arquivos temporários antigos",
        f"Arquivos em /tmp e /var/tmp sem mudança nem leitura há mais de {TMP_DAYS} dias.",
    ),
    "docker": (
        "Cache de build e imagens sem nome do Docker",
        "Só camadas que nenhum container usa. Volumes e containers não são tocados.",
    ),
}

PREVIEWS = {
    "journal": f"{JOURNAL_FIND} -printf '%s\\n' 2>/dev/null | {SUM_BYTES}",
    "apt": f"{APT_FIND} -printf '%s\\n' 2>/dev/null | {SUM_BYTES}",
    "tmp": (
        f"{TMP_FIND} -printf '%s %p\\n' 2>/dev/null | sort -rn | "
        """awk '{ s += $1; n++; if (n <= 20) print "item=" $0 } END { print "bytes=" s + 0; print "count=" n + 0 }'"""
    ),
}

RUN_SCRIPTS = {
    "journal": f"""
before=$(du -sb /var/log/journal 2>/dev/null | cut -f1)
journalctl --vacuum-time={JOURNAL_DAYS}d >/dev/null || exit 1
after=$(du -sb /var/log/journal 2>/dev/null | cut -f1)
echo "freed=$(( ${{before:-0}} - ${{after:-0}} ))"
""",
    "apt": f"""
case "$(systemctl show {UPDATE_UNIT} -p SubState --value)" in
  running|start*) echo "Há uma atualização em andamento. Espere terminar." >&2; exit 75;;
esac
before=$({APT_FIND} -printf '%s\\n' 2>/dev/null | {SUM_SIZE})
apt-get -o DPkg::Lock::Timeout=60 clean || exit 1
after=$({APT_FIND} -printf '%s\\n' 2>/dev/null | {SUM_SIZE})
echo "freed=$(( ${{before:-0}} - ${{after:-0}} ))"
""",
    "tmp": f"""
before=$({TMP_FIND} -printf '%s\\n' 2>/dev/null | {SUM_SIZE})
{TMP_FIND} -delete 2>/dev/null
after=$({TMP_FIND} -printf '%s\\n' 2>/dev/null | {SUM_SIZE})
echo "freed=$(( ${{before:-0}} - ${{after:-0}} ))"
exit 0
""",
}


def _parse_preview(text: str) -> dict:
    info: dict = {"bytes": 0, "count": 0, "sample": []}
    for line in text.splitlines():
        if line.startswith("item="):
            size, _, path = line[5:].partition(" ")
            if size.isdigit():
                info["sample"].append({"size": int(size), "path": path})
        elif line.startswith("bytes=") and line[6:].isdigit():
            info["bytes"] = int(line[6:])
        elif line.startswith("count=") and line[6:].isdigit():
            info["count"] = int(line[6:])
    return info


def cleanup_preview() -> list[dict]:
    """O que cada ação apagaria, sem apagar nada. Um item que falhou traz o erro e não derruba os outros."""
    items = []
    for item, (title, detail) in CLEANUPS.items():
        entry: dict = {"id": item, "title": title, "detail": detail, "bytes": 0, "count": 0, "sample": [], "error": ""}
        try:
            if item == "docker":
                usage = docker_usage()
                entry.update(bytes=usage["leftovers"]["size"] + usage["cache"], count=usage["leftovers"]["count"])
            else:
                entry.update(_parse_preview(_on_host(PREVIEWS[item], timeout=120)))
        except HostError as exc:
            entry["error"] = str(exc)
        items.append(entry)
    return items


def _run_cleanup(item: str) -> str:
    freed = 0
    for line in _on_host(RUN_SCRIPTS[item], timeout=300).splitlines():
        if line.startswith("freed=") and line[6:].lstrip("-").isdigit():
            freed = int(line[6:])
    return f"{human_size(max(freed, 0))} liberados"


def clean(actor: str, item: str) -> str:
    if item not in CLEANUPS:
        raise ValueError("Limpeza desconhecida.")
    if item == "docker":
        return clean_docker(actor, False)
    return _recorded(actor, f"limpeza: {CLEANUPS[item][0].lower()}", lambda: _run_cleanup(item))
# ---------- Sugestões de ajuste ----------
# Só leitura até o administrador confirmar. Cada ajuste que o painel aplica tem um comando fixo
# aqui; o id que chega da tela é só a chave deste dicionário. Volumes e containers ficam de fora.

TUNING_SCRIPT = """
echo "journal=$(du -sb /var/log/journal 2>/dev/null | cut -f1)"
echo "apt_cache=$(du -sb /var/cache/apt/archives 2>/dev/null | cut -f1)"
echo "autoremove=$(LC_ALL=C apt-get -s autoremove 2>/dev/null | grep -c '^Remv ')"
echo "tmp_old=$(find /tmp /var/tmp -xdev -mindepth 1 -mtime +10 2>/dev/null | wc -l)"
echo "stacks=$(ls -1 /srv/stacks 2>/dev/null | tr '\n' ' ')"
echo "failed=$(LC_ALL=C systemctl list-units --type=service --state=failed --plain --no-legend --no-pager 2>/dev/null | wc -l)"
exit 0
"""

# Não mexe no apt enquanto uma atualização do VerticeLab ainda roda (mesma regra de POWER_SCRIPT).
TUNING_GUARD = f"""
case "$(systemctl show {UPDATE_UNIT} -p SubState --value)" in
  running|start*) echo "Há uma atualização em andamento. Espere terminar." >&2; exit 75;;
esac
"""

# chave -> (título, comando fixo, prazo em segundos)
TUNING_ACTIONS = {
    "journal": ("limpar logs do sistema com mais de 14 dias", TUNING_GUARD + "exec journalctl --vacuum-time=14d", 120),
    "apt-cache": ("limpar o cache do apt", TUNING_GUARD + "exec apt-get -o DPkg::Lock::Timeout=300 clean", 300),
    "autoremove": (
        "remover pacotes órfãos",
        TUNING_GUARD + "exec env DEBIAN_FRONTEND=noninteractive apt-get -y -o DPkg::Lock::Timeout=300 autoremove",
        900,
    ),
}

JOURNAL_LIMIT = 200 * 1000 * 1000
APT_CACHE_LIMIT = 100 * 1000 * 1000


def _tuning_values() -> dict[str, str]:
    values = {}
    for line in _on_host(TUNING_SCRIPT, timeout=120).splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values[key] = value.strip()
    return values


def orphan_stacks(folders: list[str]) -> list[str]:
    """Pastas de /srv/stacks que não são de nenhum app instalado nem da plataforma. Só lê: nada é apagado."""
    import app_removal

    names = set()
    try:
        for c in docker.from_env(timeout=60).containers.list(all=True):
            names.add(c.name)
            project = (c.labels or {}).get("com.docker.compose.project")
            if project:
                names.add(project)
    except docker.errors.DockerException as exc:
        print(f"[host] pastas órfãs: Docker indisponível: {exc}", flush=True)
        return []
    return sorted(f for f in folders if f not in names and f not in app_removal.RESERVED and app_removal.APP_ID_RE.fullmatch(f))


def tuning() -> list[dict]:
    """Sugestões de ajuste do host. Cada item diz se o painel pode aplicá-lo (apply: id) ou só informa."""
    v = _tuning_values()

    def number(key: str) -> int:
        return int(v[key]) if v.get(key, "").isdigit() else 0

    items = []
    if number("journal") > JOURNAL_LIMIT:
        items.append({"id": "journal", "title": "Logs do sistema antigos", "detail": "Logs do journald com mais de 14 dias.", "size": number("journal"), "apply": True})
    if number("apt_cache") > APT_CACHE_LIMIT:
        items.append({"id": "apt-cache", "title": "Cache do apt", "detail": "Pacotes baixados que já foram instalados.", "size": number("apt_cache"), "apply": True})
    if number("autoremove"):
        items.append({"id": "autoremove", "title": "Pacotes órfãos", "detail": f"{number('autoremove')} pacote(s) que nada mais usa.", "size": None, "apply": True})
    if number("tmp_old"):
        items.append({"id": None, "title": "Arquivos temporários antigos", "detail": f"{number('tmp_old')} item(ns) em /tmp e /var/tmp com mais de 10 dias. Confira antes de apagar; o painel não apaga por ora.", "size": None, "apply": False})
    for name in orphan_stacks(v.get("stacks", "").split()):
        items.append({"id": None, "orphan": name, "title": f"Pasta órfã: {name}", "detail": "Em /srv/stacks, sem app instalado. Apagar é definitivo.", "size": None, "apply": False})
    if number("failed"):
        items.append({"id": None, "title": "Serviços com falha", "detail": f"{number('failed')} serviço(s) parado(s) por erro. Veja em Serviços e logs.", "size": None, "apply": False})
    return items


ORPHAN_DELETE_SCRIPT = """
case "$1" in ''|.|..|*/*) echo "Nome de pasta inválido." >&2; exit 64;; esac
exec rm -rf --one-file-system -- "/srv/stacks/$1"
"""


def delete_orphan(actor: str, name: str) -> None:
    """Apaga em definitivo uma pasta órfã. Confere a lista de novo: só entra o que o relatório mostra agora."""
    if name not in orphan_stacks(_tuning_values().get("stacks", "").split()):
        raise ValueError("Esta pasta não está na lista de órfãs. Atualize as sugestões e tente de novo.")
    _act(actor, f"apagar pasta órfã {name} de /srv/stacks", ORPHAN_DELETE_SCRIPT, name, timeout=600)


def apply_tuning(actor: str, key: str) -> None:
    if key not in TUNING_ACTIONS:
        raise ValueError("Esta sugestão não pode ser aplicada pelo painel.")
    title, script, timeout = TUNING_ACTIONS[key]
    _act(actor, f"ajuste do host: {title}", script, timeout=timeout)
