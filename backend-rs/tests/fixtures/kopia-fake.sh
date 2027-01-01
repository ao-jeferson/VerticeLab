#!/bin/bash

# Fake Kopia binary for testing backup/restore operations
# Simulates successful Kopia commands with realistic output

set -e

COMMAND="${1:-}"
ACTION="${2:-}"

case "$COMMAND" in
  snapshot)
    case "$ACTION" in
      create)
        APP="${3:-}"
        if [ -z "$APP" ]; then
          echo "Error: app name required" >&2
          exit 1
        fi
        echo "K3 repository"
        echo "  connected at: $HOME/.kopia/repository.json"
        echo "  blob format version: 1"
        echo "Creating snapshot for source: $APP"
        echo "  0 B (excludes: 0 B)"
        echo "snapshot created: $(date +%s)"
        exit 0
        ;;
      list)
        APP="${3:-}"
        if [ -z "$APP" ]; then
          echo "Error: app name required" >&2
          exit 1
        fi
        echo "root@localhost:$APP"
        echo "  2024-01-15 10:30:00 UTC @ $(date +%s)   1.5 GB drwxr-xr-x"
        echo "  2024-01-14 10:30:00 UTC @ $(date +%s)   1.5 GB drwxr-xr-x"
        exit 0
        ;;
      *)
        echo "Unknown action: $ACTION" >&2
        exit 1
        ;;
    esac
    ;;
  restore)
    SNAPSHOT_ID="${2:-}"
    APP="${3:-}"
    if [ -z "$SNAPSHOT_ID" ] || [ -z "$APP" ]; then
      echo "Error: snapshot id and app name required" >&2
      exit 1
    fi
    echo "Restoring $SNAPSHOT_ID to $APP"
    echo "Restoring 1.5 GB from snapshot"
    echo "Restore completed successfully"
    exit 0
    ;;
  *)
    echo "Unknown command: $COMMAND" >&2
    exit 1
    ;;
esac
