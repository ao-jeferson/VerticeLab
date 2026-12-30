"""Gera tests/fixtures/smart_estado_casos.json: sequência de leituras do SMART passando pelo caminho real.

Cada passo traz a hora e as leituras de disco (inclusive standby, erro e lista vazia). O Python roda
alerts.smart_step sobre um History de verdade e grava as condições, se todos deram leitura e se gravou.
O Rust (backend-rs/src/alertas_estado.rs) roda a mesma sequência sobre o próprio store e tem de bater.
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
from history import History  # noqa: E402

DIA = 86400
T0 = 1_767_139_200.0


def disco(nome, serial, state="ok", healthy=True, **contadores):
    base = {"name": nome, "serial": serial, "state": state, "healthy": healthy,
            "reallocated": 0, "pending": 0, "uncorrectable": 0, "media_errors": 0}
    base.update(contadores)
    return base


PASSOS = [
    ("primeira leitura saudável", 0, [disco("sda", "A1")]),
    ("realocados sobem: piora", 100, [disco("sda", "A1", reallocated=5)]),
    ("mesma leitura dentro das 24 h", 3600, [disco("sda", "A1", reallocated=5)]),
    ("piora expira depois de 24 h", 100 + DIA + 1, [disco("sda", "A1", reallocated=5)]),
    ("SMART passa a prever falha", 100 + 2 * DIA, [disco("sda", "A1", healthy=False, reallocated=5)]),
    ("disco em standby não dá veredito", 100 + 2 * DIA + 60, [disco("sda", "A1", state="standby", healthy=None)]),
    ("disco com erro ao ler", 100 + 2 * DIA + 120, [disco("sda", "A1", state="error", healthy=None), disco("sdb", "B2")]),
    ("nenhum disco lido", 100 + 2 * DIA + 180, []),
    ("volta a indicar saudável", 100 + 3 * DIA, [disco("sda", "A1", reallocated=5)]),
    ("sem número de série usa o nome", 100 + 3 * DIA + 60, [disco("sdc", None, pending=3)]),
    ("sem número de série, piora de pendentes", 100 + 3 * DIA + 120, [disco("sdc", None, pending=7)]),
    ("dois discos, um com erro de mídia", 100 + 3 * DIA + 180,
     [disco("sda", "A1", reallocated=5), disco("sdb", "B2", media_errors=2), disco("sdc", None, pending=7)]),
]


def rodar():
    saida = []
    with tempfile.TemporaryDirectory() as pasta:
        store = History(Path(pasta) / "history.db")
        for nome, agora, discos in PASSOS:
            condicoes, legivel, salvou = alerts.smart_step(store, discos, T0 + agora)
            saida.append({"nome": nome, "agora": T0 + agora, "discos": discos,
                          "esperado": {"condicoes": condicoes, "legivel": legivel, "salvou": salvou}})
    return saida


if __name__ == "__main__":
    casos = rodar()
    destino = RAIZ / "tests" / "fixtures" / "smart_estado_casos.json"
    destino.write_text(json.dumps(casos, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for c in casos:
        print(c["nome"], "->", [x["key"] for x in c["esperado"]["condicoes"]], c["esperado"]["legivel"])
