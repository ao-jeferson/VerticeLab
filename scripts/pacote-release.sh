#!/usr/bin/env bash
# Monta os arquivos de uma versão para anexar ao release do GitHub.
# Uso: scripts/pacote-release.sh v4.0.0 PASTA-DE-SAIDA [CLONE-DO-CATALOGO]
set -euo pipefail

TAG="$1"
mkdir -p "$2"
OUT="$(cd "$2" && pwd)"
CATALOGO="${3:-}"
REPO="https://github.com/ao-jeferson/VerticeLab"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# 1. O próprio VerticeLab. Sem imagem publicada, o painel é construído a partir da tag no GitHub.
NOME="verticelab-${TAG#v}-docker-compose"
mkdir "$WORK/$NOME"
git archive "$TAG" install.sh infra LICENSE | tar -x -C "$WORK/$NOME"
sed -i "s|^      context: \.\.$|      context: $REPO.git#$TAG|" "$WORK/$NOME/infra/docker-compose.yml"
grep -qF "context: $REPO.git#$TAG" "$WORK/$NOME/infra/docker-compose.yml"
# Fora de um clone, o install.sh não tem como descobrir o commit.
sed -i "s|^VERTICELAB_COMMIT=.*|VERTICELAB_COMMIT=$(git rev-parse --short "$TAG^{commit}")|" "$WORK/$NOME/install.sh"
grep -q '^VERTICELAB_COMMIT=[0-9a-f]\+$' "$WORK/$NOME/install.sh"
cat > "$WORK/$NOME/LEIA-ME.md" <<FIM
# VerticeLab $TAG

Em um servidor Debian, dentro desta pasta:

    sudo bash install.sh

O script instala o Docker, se faltar, gera as senhas em \`infra/.env\` e sobe o banco e o painel. Depois, abra
\`http://IP-DO-SERVIDOR:8000\` e conclua o assistente. Mantenha esta pasta: o painel usa os arquivos de \`infra/\`.

- \`infra/docker-compose.yml\`: todos os serviços. O painel é construído a partir da tag $TAG, então o servidor precisa de internet.
- \`infra/docker-compose.local.yml\`: complemento para usar só com o IP.
- \`infra/docker-compose.direct.yml\`: complemento para domínio próprio com Let's Encrypt.

O assistente escolhe o complemento certo. Guia completo: $REPO/blob/$TAG/docs/GUIA_PRODUCAO.md
FIM
(cd "$WORK" && zip -qr "$OUT/$NOME.zip" "$NOME")

# 2. Os apps da Loja, um docker-compose.yml por pasta.
if [[ -n "$CATALOGO" ]]; then
  APPS="verticelab-${TAG#v}-apps-docker-compose"
  mkdir "$WORK/$APPS"
  (cd "$CATALOGO/apps" && find . -name docker-compose.yml -print0 | tar -c --null -T -) | tar -x -C "$WORK/$APPS"
  [[ "$(find "$WORK/$APPS" -name docker-compose.yml | wc -l)" -gt 100 ]]
  cat > "$WORK/$APPS/LEIA-ME.md" <<FIM
# Apps do catálogo do VerticeLab

Um \`docker-compose.yml\` por app, como estavam no catálogo em $(date +%d/%m/%Y). Para usar um deles sem o painel:

    cd nome-do-app && docker compose up -d

Leia antes os comentários do arquivo: alguns apps pedem senhas em variáveis, e muitos foram encontrados automaticamente,
sem teste de instalação. Versão sempre atual: https://github.com/ao-jeferson/verticelab-catalogo
FIM
  (cd "$WORK" && zip -qr "$OUT/$APPS.zip" "$APPS")
fi
ls -l "$OUT"
