#!/usr/bin/env bash
# Troca do avaliador ao vivo: sobe o Rust com a chave em rust, troca para o Python e confere que cada aviso chega uma vez.
#   1) Rust com um container parado: um aviso.
#   2) Python no mesmo dado, sem repetir o aviso antigo (estado no history.db).
#   3) Python com um segundo container parado: um aviso novo (sem falha na troca).
# Precisa de Docker, da imagem alpine:3.20 e do container verticelab-ui (o auxiliar de uso). Rode a partir da raiz.
set -euo pipefail
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
DIR="${1:?pasta de trabalho}"
PORTA_NTFY=18090
ARQ="$DIR/ntfy.log"
mkdir -p "$DIR/dados"
export VERTICELAB_DATA_DIR="$DIR/dados" VERTICELAB_AUTH_FILE="$DIR/dados/auth.json"
export VERTICELAB_SESSIONS_FILE="$DIR/dados/sessions.json" HOST_PROC=/proc
printf '{"wait_minutes": 0, "repeat_hours": 6}\n' > "$DIR/dados/alerts.json"
printf '{"ntfy": {"enabled": true, "server": "http://127.0.0.1:%s", "topic": "vl-troca"}}\n' "$PORTA_NTFY" > "$DIR/dados/notifications.json"
: > "$ARQ"

RUST="" PY="" NTFY=""
limpa() {
    [ -n "$RUST" ] && kill "$RUST" 2>/dev/null || true
    [ -n "$PY" ] && kill "$PY" 2>/dev/null || true
    [ -n "$NTFY" ] && kill "$NTFY" 2>/dev/null || true
    docker rm -f vl-troca-a vl-troca-b >/dev/null 2>&1 || true
}
trap limpa EXIT

python3 "$RAIZ/tests/servidor_ntfy_falso.py" "$PORTA_NTFY" "$ARQ" &
NTFY=$!
docker rm -f verticelab-ui >/dev/null 2>&1 || true
docker run -d --name verticelab-ui python:3.12-alpine sleep 3600 >/dev/null
docker run -d --name vl-troca-a alpine:3.20 sh -c 'exit 1' >/dev/null

linhas() { wc -l < "$ARQ" | tr -d ' '; }
espera_avisos() {  # espera_avisos N SEGUNDOS
    for _ in $(seq 1 "$2"); do
        [ "$(linhas)" -ge "$1" ] && return 0
        sleep 1
    done
    return 1
}

echo "== Rust (chave em rust)"
(cd "$RAIZ/backend-rs" && VL_RUST_BIND=127.0.0.1:8100 VERTICELAB_PY_UPSTREAM=http://127.0.0.1:8000 \
    VERTICELAB_AVALIADOR_ALERTAS=rust ./target/debug/verticelab) > "$DIR/rust.log" 2>&1 &
RUST=$!
if ! espera_avisos 1 150; then
    echo "O Rust não enviou o aviso de vl-troca-a"; tail -30 "$DIR/rust.log"; exit 1
fi
kill "$RUST"; wait "$RUST" 2>/dev/null || true; RUST=""
echo "Rust enviou $(linhas) aviso(s)"

echo "== troca para Python (chave em python)"
(cd "$RAIZ/app" && VERTICELAB_AVALIADOR_ALERTAS=python python3 -m uvicorn main:app --port 8000) > "$DIR/python.log" 2>&1 &
PY=$!
for _ in $(seq 1 90); do
    curl -s -o /dev/null http://127.0.0.1:8000/ && break
    sleep 1
done

docker run -d --name vl-troca-b alpine:3.20 sh -c 'exit 1' >/dev/null
if ! espera_avisos 2 150; then
    echo "O Python não enviou o aviso de vl-troca-b"; tail -30 "$DIR/python.log"; exit 1
fi
sleep 100  # Mais de duas rodadas do Python: nada pode repetir nem chegar de novo.

python3 - "$ARQ" <<'PYEOF'
import json, sys
linhas = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
textos = [l.get("message", "") for l in linhas]
print(f"avisos recebidos: {len(textos)}")
for t in textos:
    print("  -", t.replace("\n", " | "))
assert len(textos) == 2, f"esperava 2 avisos, veio {len(textos)}"
assert sum("vl-troca-a" in t for t in textos) == 1, "vl-troca-a não chegou exatamente uma vez"
assert sum("vl-troca-b" in t for t in textos) == 1, "vl-troca-b não chegou exatamente uma vez"
print("troca ok: um aviso por container, nenhum repetido, nenhum faltando")
PYEOF
