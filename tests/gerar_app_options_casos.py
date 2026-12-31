"""Gera tests/fixtures/app_options_read_casos.json: app_options.read (formulário de um app publicado) a partir de composes de exemplo."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import app_options  # noqa: E402

APP = "meuapp"
CASOS = [
    # serviço com rota, portas, pasta do host, ambiente e limites
    {"compose": """services:
  meuapp:
    image: nginx:alpine
    container_name: meuapp
    restart: always
    mem_limit: 512m
    cpu_shares: 2048
    command: ["nginx", "-g", "daemon off;"]
    environment:
      MODO: producao
      SENHA: ${SENHA}
    ports:
      - "8080:80"
    volumes:
      - /srv/stacks/meuapp/dados:/var/lib/app
      - /srv/dados/pub:/pub:ro
    labels:
      - traefik.enable=true
      - traefik.http.routers.meuapp.rule=Host(`meuapp.exemplo.com`)
      - traefik.http.routers.meuapp.middlewares=meuapp-ratelimit@docker
      - traefik.http.services.meuapp.loadbalancer.server.port=80
    networks:
      - proxy
""", "known": ["/var/lib/app", "/cache"], "dominio": "exemplo.com"},
    # serviço sem rota, com banco e socket do Docker
    {"compose": """services:
  meuapp:
    image: ghcr.io/x/y:1.2
    container_name: meuapp
    restart: "on-failure:3"
    privileged: true
    cap_add: [NET_ADMIN, SYS_BOOT]
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
    ports:
      - target: 9000
        published: 9001
        protocol: udp
  meuapp-db:
    image: postgres:16
""", "known": [], "dominio": "exemplo.com"},
    # sem o serviço principal
    {"compose": "services:\n  outro:\n    image: x\n", "known": [], "dominio": "exemplo.com"},
]
saida = []
for caso in CASOS:
    esperado = app_options.read(caso["compose"], APP, caso["known"], caso["dominio"])
    saida.append({"compose": caso["compose"], "known": caso["known"], "dominio": caso["dominio"], "esperado": esperado})
Path(__file__).parent.joinpath("fixtures", "app_options_read_casos.json").write_text(
    json.dumps(saida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(len(saida), "casos")
