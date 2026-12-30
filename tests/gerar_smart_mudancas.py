"""Gera tests/fixtures/smart_mudancas_casos.json com alerts.smart_with_changes (o mesmo que a rota /api/disks/smart usa).

Uso: python3 tests/gerar_smart_mudancas.py
"""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
import history  # noqa: E402

DISCOS = [
    {"name": "sda", "serial": "WD-ABC", "model": "HD"},
    {"name": "nvme0n1", "serial": "", "model": "NVMe"},
    {"name": "sdb", "serial": "", "model": "Sem serial"},
]


def entrada(ts: int, disco: str, texto: str, pior: int) -> dict:
    return {"ts": ts, "disk": disco, "text": texto, "worse": pior}


CASOS = [
    {"nome": "sem mudancas", "discos": DISCOS, "log": []},
    {"nome": "mudancas por serial e por nome", "discos": DISCOS, "log": [
        entrada(1767100000, "WD-ABC", "setor realocado", 1),
        entrada(1767090000, "nvme0n1", "temperatura normal", 0),
        entrada(1767080000, "sdb", "voltou ao normal", 0),
    ]},
    {"nome": "mais de dez mudancas corta em dez, mais recentes primeiro",
     "discos": DISCOS,
     "log": [entrada(1767000000 - i * 60, "WD-ABC", f"mudanca {i}", i % 2) for i in range(12)]},
]


def gera() -> list[dict]:
    saida = []
    for caso in CASOS:
        esperado = alerts.smart_with_changes(caso["discos"], caso["log"], history.iso)
        saida.append({"nome": caso["nome"], "discos": caso["discos"], "log": caso["log"], "esperado": esperado})
    return saida


if __name__ == "__main__":
    destino = RAIZ / "tests" / "fixtures" / "smart_mudancas_casos.json"
    destino.write_text(json.dumps(gera(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{destino} gravado")
