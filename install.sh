#!/usr/bin/env bash
set -euo pipefail

echo "=== VerticeLab Bootstrap (Debian Minimal) ==="

if [[ $EUID -ne 0 ]]; then
  echo "Execute como root: sudo bash install.sh"
  exit 1
fi

apt-get update && apt-get install -y curl git ca-certificates gnupg ufw fail2ban openssl

if ! command -v docker >/dev/null 2>&1; then
  echo "Instalando Docker Engine..."
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/debian/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/debian $(. /etc/os-release && echo "$VERSION_CODENAME") stable" > /etc/apt/sources.list.d/docker.list
  apt-get update && apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
fi

mkdir -p /srv/stacks /srv/backups

docker network inspect proxy >/dev/null 2>&1 || docker network create proxy

# Gera infra/.env com segredos aleatórios. Só pergunta o que o compose precisa
# na subida (domínio e túnel). Repositório, token do GitHub e admin ficam
# para o assistente de primeiro uso na UI.
if [[ ! -f infra/.env ]]; then
  if [[ ! -t 0 ]]; then
    echo "ERRO: infra/.env não existe. Rode o install.sh num terminal interativo."
    exit 1
  fi
  read -rp "Domínio (ex.: cerbero.top): " DOMAIN_IN
  if [[ -z "$DOMAIN_IN" ]]; then
    echo "ERRO: o domínio é obrigatório."
    exit 1
  fi
  read -rsp "Token do túnel Cloudflare (Enter para pular): " CF_IN
  echo
  umask 077
  gen() { openssl rand -hex 32; }
  cat > infra/.env <<EOF
DOMAIN=$DOMAIN_IN
CLOUDFLARE_TUNNEL_TOKEN=$CF_IN
VERTICELAB_PG_PASSWORD=$(gen)
KOMODO_PASSKEY=$(gen)
KOMODO_INIT_ADMIN_USERNAME=admin
KOMODO_INIT_ADMIN_PASSWORD=$(gen)
KOPIA_USER=admin
KOPIA_PASSWORD=$(gen)
TERMINAL_TOKEN=
GIT_REPO_URL=
GIT_BRANCH=main
GIT_USER_NAME=VerticeLab Bot
GIT_USER_EMAIL=
GITHUB_TOKEN=
KOMODO_API_URL=http://verticelab-komodo-core:9120
KOMODO_API_KEY=
KOMODO_API_SECRET=
KOMODO_SYNC_NAME=
EOF
  chmod 600 infra/.env
  echo "infra/.env criado com segredos gerados (permissão 600)."
fi

echo "Subindo infraestrutura base do VerticeLab..."
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --build

echo "=== VerticeLab instalado com sucesso ==="
