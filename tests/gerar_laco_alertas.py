"""Gera tests/fixtures/laco_alertas_casos.json: uma linha do tempo de alertas rodada pelo Python de verdade.

Cada rodada (1 minuto) traz as condições e os tipos não lidos. O Python (app/alerts.py Tracker, com
app/history.py como estado) diz quais avisos saem em cada rodada. No meio do alerta aberto de
"temp:" (rodada HANDOVER) o banco é copiado: o Rust retoma dali e tem de enviar exatamente o mesmo.
"""
import base64
import json
import shutil
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
from history import History  # noqa: E402

T0 = 1_767_139_200.0  # 00:00 UTC
HANDOVER = 200
RODADAS = 600
SETTINGS = {
    "wait_minutes": 3,
    "repeat_hours": 6,
    "quiet": {"enabled": True, "start": "00:30", "end": "00:45", "timezone": "UTC"},
}


def condicoes(m):
    out = []
    if 0 <= m <= 4 or 40 <= m <= 47 or 150 <= m <= 160:
        out.append({"key": "disk:sda1:/", "kind": "disk", "app": "", "text": "Disco sda1 em 91% de uso (/)"})
    if 5 <= m <= 7:
        out.append({"key": "app:web", "kind": "app", "app": "web", "text": "web: parado"})
    if 10 <= m <= 20:
        out.append({"key": "smart:S9", "kind": "smart", "app": "", "text": "Disco sdb: o SMART prevê falha. Faça backup e planeje a troca"})
    if 32 <= m <= 60:
        out.append({"key": "memory:", "kind": "memory", "app": "", "text": "Memória em 95% de uso"})
    if 100 <= m <= 500:
        out.append({"key": "temp:", "kind": "temp", "app": "", "text": "Processador a 82,5 °C"})
    return out


def unread(m):
    return ("disk",) if 60 <= m <= 62 else ()


def rodar(caminho):
    """Roda o Tracker do Python; devolve (envios por rodada, banco copiado na rodada HANDOVER)."""
    store = History(caminho)
    tracker = alerts.Tracker(store, T0)
    envios, snapshot = [], None
    for m in range(RODADAS):
        now = T0 + 60 * m
        send = tracker.step(condicoes(m), SETTINGS, now, unread(m))
        if send:
            tracker.mark_sent(send, now)
        envios.append([c["key"] for c in send])
        if m == HANDOVER:
            store._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            snapshot = base64.b64encode(caminho.read_bytes()).decode("ascii")
    return envios, snapshot


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as pasta:
        envios, snapshot = rodar(Path(pasta) / "history.db")
    saida = {
        "t0": T0,
        "handover": HANDOVER,
        "settings": SETTINGS,
        "rodadas": [{"minuto": m, "condicoes": condicoes(m), "unread": list(unread(m))} for m in range(RODADAS)],
        "envios": envios,
        "banco_na_rodada_handover": snapshot,
    }
    destino = RAIZ / "tests" / "fixtures" / "laco_alertas_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False) + "\n", encoding="utf-8")
    total = sum(len(e) for e in envios)
    print(f"{RODADAS} rodadas, {total} avisos enviados, em {destino}")
    print({m: e for m, e in enumerate(envios) if e})
