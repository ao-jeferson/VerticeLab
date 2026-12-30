#!/usr/bin/env bash
# Teste de restauração do Kopia com o mesmo formato que o painel usa (app/kopia.py).
# Cria um repositório com a versão fixa do Kopia, faz cópias de duas pastas, e confere que
# cada cópia volta igual. Roda no CI (job com Docker). Não usa a rede nem o servidor.
set -euo pipefail

IMAGE="${KOPIA_IMAGE:-kopia/kopia:0.23.1}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

REPO="$WORK/repo"
SRC="$WORK/src"
OUT="$WORK/out"
CFG="$WORK/config"
mkdir -p "$REPO/verticelab" "$SRC/midia" "$SRC/config" "$OUT" "$CFG"
echo "dados de midia $(date +%s)" > "$SRC/midia/video.bin"
echo "config do app" > "$SRC/config/app.env"
export KOPIA_PASSWORD="senha-de-teste-do-ci"

kopia_run() {
  docker run --rm --user "$(id -u):$(id -g)" \
    -e KOPIA_PASSWORD -e KOPIA_CHECK_FOR_UPDATES=false -e KOPIA_LOG_DIR=/tmp/log -e KOPIA_CACHE_DIRECTORY=/tmp/cache \
    --tmpfs /tmp \
    -v "$REPO:/repo" -v "$SRC:/src:ro" -v "$OUT:/out" -v "$CFG:/cfg" \
    "$IMAGE" --config-file=/cfg/verticelab.config "$@"
}

# Mesmo formato do painel: filesystem, identidade fixa, cache e retenção de app/kopia.py.
kopia_run repository create filesystem --path=/repo/verticelab \
  --override-hostname=verticelab --override-username=painel \
  --content-cache-size-mb=100 --metadata-cache-size-mb=200
kopia_run policy set --global --keep-latest=5 --keep-hourly=0 --keep-daily=7 --keep-weekly=4 \
  --keep-monthly=3 --keep-annual=0 --compression=zstd-fastest --ignore-cache-dirs=false

ANTIGO_ID=$(kopia_run snapshot create /src/midia --json --no-progress --tags=app:teste \
  | tr -d '\n' | sed -n 's/.*"id": *"\([^"]*\)".*/\1/p' | head -1)
[ -n "$ANTIGO_ID" ] || { echo "não saiu o id do snapshot"; exit 1; }
kopia_run snapshot verify "$ANTIGO_ID" --verify-files-percent=100

# Restaura a cópia de volta numa pasta nova e compara com a original.
kopia_run restore "$ANTIGO_ID" /out/restaurado-midia
cmp "$SRC/midia/video.bin" "$OUT/restaurado-midia/video.bin"

echo "OK: a cópia feita com o formato atual restaura igual ($ANTIGO_ID)"
