"""Gera tests/fixtures/backup_alertas_casos.json a partir de app_backup.alerts() e paused_apps() de verdade.

Cada caso grava um app-backups.json temporário (ou um arquivo inválido) e, quando há operação, define o job
em memória. O Rust (backend-rs/src/alertas_backup.rs) lê o mesmo fixture.
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_backup  # noqa: E402


def _rodar(estado, job=None, texto=None):
    with tempfile.TemporaryDirectory() as pasta:
        arquivo = Path(pasta) / "app-backups.json"
        if texto is not None:
            arquivo.write_text(texto, encoding="utf-8")
        elif estado is not None:
            arquivo.write_text(json.dumps(estado), encoding="utf-8")
        antigo = app_backup.STATE_FILE
        app_backup.STATE_FILE = arquivo
        app_backup._job = job
        try:
            return {"alertas": app_backup.alerts(), "pausados": sorted(app_backup.paused_apps())}
        finally:
            app_backup.STATE_FILE = antigo
            app_backup._job = None


CASOS = [
    {"nome": "sem arquivo: nenhum alerta", "estado": None},
    {"nome": "backup diário falhou", "estado": {"apps": {"nginx": {"frequency": "daily", "last": {"state": "failed", "message": "disco cheio"}}}}},
    {"nome": "backup semanal saiu com aviso", "estado": {"apps": {"vikunja": {"frequency": "weekly", "last": {"state": "warning", "message": "1 arquivo pulado"}}}}},
    {"nome": "agenda desligada não alerta", "estado": {"apps": {"nginx": {"frequency": "off", "last": {"state": "failed", "message": "x"}}}}},
    {"nome": "último ok não alerta", "estado": {"apps": {"nginx": {"frequency": "daily", "last": {"state": "ok", "message": ""}}}}},
    {"nome": "sem último backup não alerta", "estado": {"apps": {"nginx": {"frequency": "daily"}}}},
    {"nome": "arquivo inválido vira alerta geral", "texto": "{não é json"},
    {"nome": "operação pausa o app e outros da fila", "estado": {}, "job": {"app": "nginx", "pauses": ["gitea", "nginx"]}},
    {"nome": "sem operação não pausa nada", "estado": {}, "job": None},
]

if __name__ == "__main__":
    saida = []
    for caso in CASOS:
        resultado = _rodar(caso.get("estado"), caso.get("job"), caso.get("texto"))
        saida.append({"nome": caso["nome"], "estado": caso.get("estado"), "texto": caso.get("texto"),
                      "job": caso.get("job"), "esperado": resultado})
    destino = RAIZ / "tests" / "fixtures" / "backup_alertas_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in saida:
        print(c["nome"], "->", c["esperado"])
