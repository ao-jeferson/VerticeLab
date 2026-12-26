#!/bin/sh
# Comandos de um Debian com systemd, que o servidor descartável (Alpine) não tem. Só guardam o que foi pedido:
# nada é instalado, reiniciado nem desligado. O subir.js copia este arquivo com o nome de cada comando.
D=/var/lib/e2e-host
mkdir -p "$D"
nome=$(basename "$0")
echo "$nome $*" >> "$D/comandos"
case "$nome $*" in
  "hostnamectl --static") cat "$D/hostname" 2>/dev/null || hostname ;;
  "hostnamectl set-hostname "*) echo "$2" > "$D/hostname" ;;
  "timedatectl show"*) cat "$D/timezone" 2>/dev/null || echo UTC ;;
  "timedatectl set-timezone "*) echo "$2" > "$D/timezone" ;;
  "systemctl show verticelab-update -p ActiveState"*) if [ -e "$D/atualizado" ]; then echo active; else echo inactive; fi ;;
  "systemctl show verticelab-update -p SubState"*) if [ -e "$D/atualizado" ]; then echo exited; else echo dead; fi ;;
  "systemctl list-units"*)
    echo "cron.service loaded active running Agendador de tarefas"
    echo "docker.service loaded active running Docker" ;;
  "systemd-run --unit=verticelab-update"*) touch "$D/atualizado" ;;
  "journalctl -u verticelab-update"*) if [ -e "$D/atualizado" ]; then echo "2 pacotes atualizados"; fi ;;
  "journalctl "*--unit=cron.service*) echo "2026-01-01T00:00:00 servidor-e2e cron[1]: tarefa de teste executada" ;;
  "journalctl "*) echo "2026-01-01T00:00:00 servidor-e2e kernel: linha de teste" ;;
  "apt-get -s upgrade"*) [ -e "$D/atualizado" ] || printf 'Inst curl [1] (2)\nInst openssl [1] (2)\n' ;;
esac
