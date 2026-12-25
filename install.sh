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

# Caminho absoluto de infra/ no host. O backend monta este mesmo caminho dentro
# do container para rodar o docker compose das dependências depois do assistente.
INFRA_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/infra" && pwd)"

# Gera infra/.env com segredos aleatórios. Domínio e token do túnel NÃO são
# perguntados aqui: o assistente de primeiro uso coleta e sobe as dependências.
if [[ ! -f "$INFRA_DIR/.env" ]]; then
  umask 077
  gen() { openssl rand -hex 32; }
  cat > "$INFRA_DIR/.env" <<EOF
VERTICELAB_HOST_INFRA=$INFRA_DIR
DOMAIN=
CLOUDFLARE_TUNNEL_TOKEN=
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
  chmod 600 "$INFRA_DIR/.env"
  echo "infra/.env criado com segredos gerados (permissão 600)."
fi

echo "Subindo a base do VerticeLab (banco e painel)..."
docker compose -f "$INFRA_DIR/docker-compose.yml" --env-file "$INFRA_DIR/.env" up -d --build

echo "=== Base instalada. Abra http://IP-DA-VM:8000 e conclua o assistente de primeiro uso ==="
