#!/usr/bin/env bash
set -euo pipefail

echo "=== VerticeLab Bootstrap (Debian Minimal) ==="

if [[ $EUID -ne 0 ]]; then
  echo "Execute como root: sudo bash install.sh"
  exit 1
fi

apt-get update && apt-get install -y curl git ca-certificates gnupg ufw fail2ban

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

if [[ ! -f infra/.env ]]; then
  echo "ERRO: Copie infra/.env.example para infra/.env e preencha as variáveis antes de subir."
  exit 1
fi

echo "Subindo infraestrutura base do VerticeLab..."
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d --build

echo "=== VerticeLab instalado com sucesso ==="
