"""Gera tests/fixtures/containers_casos.json com a saída do Python para _build_containers().

Rodar na raiz: python3 tests/gerar_containers_casos.py. O Docker é trocado por containers falsos, com o formato
de inspect (Config, State, HostConfig, NetworkSettings). A paridade com o Rust é testada em
backend-rs/src/containers_view.rs, que lê os mesmos casos de entrada.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402

LAN_IP = "192.168.1.10"


def attrs(name, image, status="running", labels=None, ports=None, bindings=None, health=None,
          exit_code=0, restart="no", networks=("bridge",)):
    labels = dict(labels or {})
    return {
        "Name": "/" + name,
        "Config": {"Image": image, "Labels": labels},
        "State": {"Status": status, "ExitCode": exit_code, **({"Health": {"Status": health}} if health else {})},
        "HostConfig": {"RestartPolicy": {"Name": restart}, "PortBindings": bindings or {}},
        "NetworkSettings": {"Ports": ports or {}, "Networks": {n: {} for n in sorted(networks)}},
    }


def publicada(porta_interna, porta_host, ip="0.0.0.0", proto="tcp"):
    cabecalho = {f"{porta_interna}/{proto}": [{"HostIp": ip, "HostPort": str(porta_host)}]}
    return cabecalho


NEXTCLOUD = "nextcloud"
ENTRADA = [
    # Projeto com vários containers: app, banco, cache e tarefa, com rota do Traefik.
    attrs("nextcloud", "nextcloud:latest", labels={
        "com.docker.compose.project": NEXTCLOUD, "com.docker.compose.service": NEXTCLOUD,
        "traefik.http.routers.nextcloud.rule": "Host(`nuvem.exemplo.test`)"},
        ports=publicada(80, 8081), bindings=publicada(80, 8081), health="healthy"),
    attrs("nextcloud-db", "postgres:16", labels={
        "com.docker.compose.project": NEXTCLOUD, "com.docker.compose.service": "db"},
        health="healthy", networks=("nextcloud_default",)),
    attrs("nextcloud-redis", "redis:7-alpine", labels={
        "com.docker.compose.project": NEXTCLOUD, "com.docker.compose.service": "redis"}, health=None),
    attrs("nextcloud-cron", "nextcloud:latest", restart="always", labels={
        "com.docker.compose.project": NEXTCLOUD, "com.docker.compose.service": "cron"}),
    # Parado sem erro e sem reinício: tarefa que terminou.
    attrs("bkp-task", "alpine:3", status="exited", exit_code=0, labels={
        "com.docker.compose.project": "backup", "com.docker.compose.service": "bkp"}),
    # Parado com erro e com reinício automático: não é tarefa.
    attrs("vaultwarden", "vaultwarden/server:latest", status="exited", exit_code=1, restart="always",
          health="unhealthy"),
    # Reiniciando, sem portas.
    attrs("uptime-kuma", "louislam/uptime-kuma:1", status="restarting", restart="always"),
    # Sem projeto do Compose, só a porta publicada: link direto pelo IP da rede local.
    attrs("avulso-redis", "redis:7", ports=publicada(6379, 6379), bindings=publicada(6379, 6379)),
    # Ícone instalado pelo id do catálogo, e a porta HTTPS do app (calibre tem https_port 8181).
    attrs("jellyfin", "jellyfin/jellyfin:latest", ports={**publicada(8096, 8096), **publicada(8181, 8181)},
          bindings={**publicada(8096, 8096), **publicada(8181, 8181)}),
    attrs("calibre", "lscr.io/linuxserver/calibre:latest", ports={**publicada(8080, 8080), **publicada(8181, 8181)},
          bindings={**publicada(8080, 8080), **publicada(8181, 8181)}, labels={
              "com.docker.compose.project": "calibre", "com.docker.compose.service": "calibre"}),
    # Porta só em loopback não serve por IP da rede: sem link.
    attrs("loopback-app", "nginx:alpine", ports=publicada(80, 9000, ip="127.0.0.1"),
          bindings=publicada(80, 9000, ip="127.0.0.1")),
    # Porta só UDP: não conta como porta do app.
    attrs("dns-udp", "coredns/coredns:latest", ports=publicada(53, 53, proto="udp"),
          bindings=publicada(53, 53, proto="udp")),
    # Rota do Traefik sem domínio (termina em ".") cai para a porta direta.
    attrs("komodo", "ghcr.io/moghtech/komodo-core:latest", ports=publicada(9120, 9120),
          bindings=publicada(9120, 9120), labels={
              "traefik.http.routers.komodo.rule": "Host(`komodo.`)"}),
    # Container do próprio painel auxiliar: fica de fora.
    attrs("verticelab-helper", "verticelab/helper:1", labels={"verticelab.helper": "1"}),
]


def como_container(item):
    return SimpleNamespace(name=item["Name"].lstrip("/"), status=item["State"]["Status"],
                           labels=item["Config"]["Labels"], attrs=item)


def gerar():
    client = SimpleNamespace(containers=SimpleNamespace(list=lambda all: [como_container(i) for i in ENTRADA]))
    with mock.patch("docker.from_env", return_value=client), \
         mock.patch.object(main.admin_sync, "read_setting", side_effect=lambda k: LAN_IP if k == "LAN_IP" else ""):
        saida = main._build_containers()
    assert "error" not in saida, saida
    return {"lan_ip": LAN_IP, "entrada": ENTRADA, "saida": saida["containers"]}


if __name__ == "__main__":
    out = ROOT / "tests" / "fixtures" / "containers_casos.json"
    out.write_text(json.dumps(gerar(), ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"gravado {out}")
