"""Lado Python da comparação ao vivo dos backups: app_backup.alerts() lendo o mesmo app-backups.json.

Usa o diretório de dados de BACKUP_ESTADO (o arquivo se chama app-backups.json, como no app).
Imprime os alertas ordenados por chave, no mesmo formato do teste Rust.
"""
import json
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
caminho = Path(os.environ.get("BACKUP_ESTADO", "/var/lib/verticelab/app-backups.json"))
os.environ["VERTICELAB_DATA_DIR"] = str(caminho.parent)
import app_backup  # noqa: E402

if __name__ == "__main__":
    alertas = sorted(
        ({"key": a["key"], "app": a["app"], "text": a["text"]} for a in app_backup.alerts()),
        key=lambda a: a["key"],
    )
    print(json.dumps(alertas, sort_keys=True))
