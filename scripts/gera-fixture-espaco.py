"""Gera tests/fixtures/backup_espaco_casos.json com app_backup._check_space do Python (repositório falso)."""
import json, os, pathlib, sys
RAIZ = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import app_backup  # noqa: E402

class Repo:
    def __init__(self, livre):
        self.livre = livre
    def available(self):
        return self.livre

GIB = app_backup.GIB if hasattr(app_backup, "GIB") else 1 << 30
CASOS = [
    {"total": 10 * GIB, "livre": 100 * GIB, "salvos": []},
    {"total": 10 * GIB, "livre": 10 * GIB, "salvos": []},
    {"total": 10 * GIB, "livre": 11 * GIB, "salvos": [{"size": 4 * GIB}]},
    {"total": 1 * GIB, "livre": 1 * GIB - 1, "salvos": []},
    {"total": None, "livre": 50 * GIB, "salvos": []},
]
saida = []
for c in CASOS:
    try:
        app_backup._check_space(Repo(c["livre"]), "blog", c["total"], c["salvos"])
        resultado = {"ok": True}
    except app_backup.BackupError as exc:
        resultado = {"ok": False, "erro": str(exc)}
    saida.append({**c, "esperado": resultado})
print(json.dumps(saida, indent=2))
