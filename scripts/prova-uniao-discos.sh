#!/usr/bin/env bash
# Prova da união de discos (cartão #8), com discos de laço. Só roda como root, num job ou VM descartável.
# Usa os mesmos comandos fixos do servidor (app/host_union.py). Restaura /etc/fstab ao fim.
# Uso: sudo bash scripts/prova-uniao-discos.sh
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then echo "Precisa rodar como root." >&2; exit 2; fi
for cmd in losetup mkfs.ext4 mergerfs python3; do
  command -v "$cmd" >/dev/null || { echo "Falta $cmd." >&2; exit 2; }
done

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
FSTAB_BAK="$TMP/fstab.bak"
cp /etc/fstab "$FSTAB_BAK"
D1=/mnt/prova-d1; D2=/mnt/prova-d2; UNIAO=/mnt/prova-uniao
LOOPS=()

cleanup() {
  set +e
  mountpoint -q "$UNIAO" && umount "$UNIAO"
  mountpoint -q "$D1" && umount "$D1"
  mountpoint -q "$D2" && umount "$D2"
  for l in "${LOOPS[@]:-}"; do [ -n "$l" ] && losetup -d "$l"; done
  cp "$FSTAB_BAK" /etc/fstab
  rm -rf "$TMP"
}
trap cleanup EXIT

ok()   { echo "ok - $1"; }
fail() { echo "FALHOU - $1" >&2; exit 1; }
check() { if eval "$2"; then ok "$1"; else fail "$1"; fi; }

# Scripts exatos do servidor, lidos do módulo.
read_script() { (cd "$ROOT/app" && python3 -c "import host_union,sys; sys.stdout.write(getattr(host_union, '$1'))"); }
MOUNT_SCRIPT="$(read_script MOUNT_SCRIPT)"
UNMOUNT_SCRIPT="$(read_script UNMOUNT_SCRIPT)"

mkdir -p "$D1" "$D2"
for n in 1 2; do
  img="$TMP/disco$n.img"
  truncate -s 6G "$img"  # acima do minfreespace padrão do mergerfs (4G)
  loop=$(losetup -f --show "$img"); LOOPS+=("$loop")
  mkfs.ext4 -q "$loop"
done
LOOP1="${LOOPS[0]}"; LOOP2="${LOOPS[1]}"
mount "$LOOP1" "$D1"; mount "$LOOP2" "$D2"
echo "Discos de laço: $LOOP1 em $D1, $LOOP2 em $D2"

# Arquivos originais, um em cada disco.
echo "arquivo do disco 1" > "$D1/a.txt"
echo "arquivo do disco 2" > "$D2/b.txt"
SUM_A=$(sha256sum "$D1/a.txt" | cut -d' ' -f1)
SUM_B=$(sha256sum "$D2/b.txt" | cut -d' ' -f1)

# 1. Unir (mesmo script do servidor).
bash -c "$MOUNT_SCRIPT" bash "$UNIAO" "$D1" "$D2" >/dev/null
check "a união monta em $UNIAO" "mountpoint -q '$UNIAO'"
check "a união mostra os arquivos dos dois discos" "[ -f '$UNIAO/a.txt' ] && [ -f '$UNIAO/b.txt' ]"

# 2. Gravar um arquivo novo pela união: ele cai em um só disco.
echo "arquivo novo" > "$UNIAO/c.txt"
ON1=$([ -f "$D1/c.txt" ] && echo 1 || echo 0)
ON2=$([ -f "$D2/c.txt" ] && echo 1 || echo 0)
check "arquivo novo grava em um só disco" "[ $((ON1 + ON2)) -eq 1 ]"

# 3. Reiniciar a união: desmonta e volta pelo /etc/fstab.
umount "$UNIAO"
mount "$UNIAO"
check "a união volta depois de reiniciada" "mountpoint -q '$UNIAO' && [ -f '$UNIAO/a.txt' ] && [ -f '$UNIAO/c.txt' ]"

# 4. Desfazer pelo script do servidor.
bash -c "$UNMOUNT_SCRIPT" bash "$UNIAO" >/dev/null
check "a união é desfeita" "! mountpoint -q '$UNIAO' && ! grep -qF ' $UNIAO fuse.mergerfs ' /etc/fstab"
check "os arquivos originais continuam em cada disco" "[ \"\$(sha256sum '$D1/a.txt' | cut -d' ' -f1)\" = '$SUM_A' ] && [ \"\$(sha256sum '$D2/b.txt' | cut -d' ' -f1)\" = '$SUM_B' ]"
check "o arquivo novo continua no disco em que foi gravado" "[ -f '$D1/c.txt' ] || [ -f '$D2/c.txt' ]"

# 5. Recusas do plano, com os volumes reais do host.
RECUSAS=$(cd "$ROOT/app" && python3 - "$UNIAO" "$D1" "$D2" <<'PY'
import sys, host_union
uniao, d1, d2 = sys.argv[1:4]
# volume que já está numa união: d1 aparece como fonte de outra união
r = host_union.plan([d1, d2], "/mnt/prova-destino", unions=[{"sources": [d1, "/mnt/outro"], "target": "/mnt/outra"}])
print("ja_unido" if any("já faz parte de outra união" in e for e in r["errors"]) else "ja_unido_FALHOU")
# disco do sistema: o volume da raiz compartilha disco com d1
import unittest.mock as m
vols = [{"mount": "/", "fs": "ext4", "disks": ["loop9"], "read_only": False, "total_gb": 1, "used_gb": 0, "percent": 0, "source": "/dev/loop9"},
        {"mount": d1, "fs": "ext4", "disks": ["loop9"], "read_only": False, "total_gb": 1, "used_gb": 0, "percent": 0, "source": "/dev/loop9"},
        {"mount": d2, "fs": "ext4", "disks": ["loop8"], "read_only": False, "total_gb": 1, "used_gb": 0, "percent": 0, "source": "/dev/loop8"}]
with m.patch.object(host_union.host_disks, "host_volumes", return_value=vols), m.patch.object(host_union, "_smart_by_disk", return_value={}):
    r = host_union.plan([d1, d2], "/mnt/prova-destino", unions=[])
print("sistema" if any("disco do sistema" in e for e in r["errors"]) else "sistema_FALHOU")
PY
)
check "recusa volume que já está numa união" "echo '$RECUSAS' | grep -qx ja_unido"
check "recusa volume no disco do sistema" "echo '$RECUSAS' | grep -qx sistema"

echo "Prova concluída."
