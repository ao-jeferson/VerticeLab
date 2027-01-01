#!/bin/sh
# Atualiza só o agente Komodo Periphery deste host, com saúde conferida e
# volta automática para a versão anterior se o agente não responder.
#
# Uso: update.sh <versao-alvo> [pasta-do-agente]
#   pasta padrão: /srv/stacks/verticelab-periphery (docker-compose.yml + .env)
#
# Quem chama é o painel, por SSH na tailnet, com comando fixo. Este script
# nunca imprime segredo: a saída é só resultado e versões.
# Saída: result=updated|rolled_back|unchanged version=<v> previous=<v>
# Código: 0 atualizado/sem mudança, 2 voltou para a anterior, 1 erro.
set -eu

TARGET="${1:-}"
DIR="${2:-/srv/stacks/verticelab-periphery}"
SERVICE="komodo-periphery"
CONTAINER="verticelab-komodo-periphery"

case "$TARGET" in
  ''|*[!0-9A-Za-z._-]*)
    echo "result=error reason=invalid-version"
    exit 1
    ;;
esac
if [ ! -f "$DIR/docker-compose.yml" ] || [ ! -f "$DIR/.env" ]; then
  echo "result=error reason=agent-not-installed"
  exit 1
fi
cd "$DIR"

# Lê só as chaves necessárias, sem imprimir o arquivo (ele tem a passkey).
env_value() {
  sed -n "s/^$1=//p" .env | tail -n 1
}
PREVIOUS="$(env_value PERIPHERY_TAG)"
[ -n "$PREVIOUS" ] || PREVIOUS="1.19.5"
BIND_IP="$(env_value PERIPHERY_BIND_IP)"

if [ "$PREVIOUS" = "$TARGET" ]; then
  echo "result=unchanged version=$TARGET previous=$PREVIOUS"
  exit 0
fi

# Saúde: container rodando e a porta do agente respondendo no IP da tailnet
# (qualquer resposta HTTP conta; sem resposta, o agente não subiu).
healthy() {
  state="$(docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || true)"
  [ "$state" = "running" ] || return 1
  if [ -n "$BIND_IP" ] && command -v curl >/dev/null 2>&1; then
    code="$(curl -sk -o /dev/null -w '%{http_code}' --max-time 5 "https://$BIND_IP:8120/" || true)"
    [ -n "$code" ] && [ "$code" != "000" ] || return 1
  fi
  return 0
}

wait_healthy() {
  tries=0
  while [ "$tries" -lt 30 ]; do
    if healthy; then
      return 0
    fi
    tries=$((tries + 1))
    sleep 2
  done
  return 1
}

set_tag() {
  if grep -q '^PERIPHERY_TAG=' .env; then
    sed -i.bak "s/^PERIPHERY_TAG=.*/PERIPHERY_TAG=$1/" .env
    rm -f .env.bak
  else
    printf 'PERIPHERY_TAG=%s\n' "$1" >>.env
  fi
}

cp .env .env.antes-do-update
set_tag "$TARGET"
# Só o serviço do agente: nenhum outro container deste host é tocado.
if docker compose pull "$SERVICE" >/dev/null 2>&1 && docker compose up -d "$SERVICE" >/dev/null 2>&1 && wait_healthy; then
  rm -f .env.antes-do-update
  echo "result=updated version=$TARGET previous=$PREVIOUS"
  exit 0
fi

# Não respondeu: volta para a imagem anterior e confere a saúde de novo.
cp .env.antes-do-update .env
rm -f .env.antes-do-update
docker compose up -d "$SERVICE" >/dev/null 2>&1 || true
if wait_healthy; then
  echo "result=rolled_back version=$PREVIOUS previous=$PREVIOUS"
else
  echo "result=error reason=rollback-unhealthy version=$PREVIOUS previous=$PREVIOUS"
fi
exit 2
