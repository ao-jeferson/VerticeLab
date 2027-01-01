"""Gera tests/fixtures/alertas_excluir_casos.json: excluir alertas (POST /api/alerts/delete) rodado pelo Python de verdade.

Linha do tempo de rodadas (1 minuto) com exclusões no meio: pela chave, pela linha do histórico e todas.
Depois de cada rodada o fixture guarda os envios, a lista de GET /api/alerts (ALERTS_NOW sem os escondidos)
e o histórico visível. O Rust (alertas_estado::Tracker::delete, hidden e since) tem de dar o mesmo.
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
import history  # noqa: E402
from history import History  # noqa: E402

T0 = 1_767_139_200.0  # 00:00 UTC
RODADAS = 40
SETTINGS = {
    "wait_minutes": 2,
    "repeat_hours": 6,
    "quiet": {"enabled": False, "start": "22:00", "end": "07:00", "timezone": "UTC"},
}
# Rodada -> exclusão feita logo depois da leitura: (keys, índices no histórico visível, all).
EXCLUSOES = {
    5: (["app:web"], [], False),
    9: ([], [0], False),
    14: (["disk:sda1:/", "nao:existe"], [], False),
    22: ([], [], True),
    30: ([], [999], False),
}


def condicoes(m):
    out = []
    if 1 <= m <= 18 or 25 <= m <= 35:
        out.append({"key": "disk:sda1:/", "kind": "disk", "app": "", "text": f"Disco sda1 em {90 + m % 5}% de uso (/)"})
    if 0 <= m <= 12 or 20 <= m <= 30:
        out.append({"key": "app:web", "kind": "app", "app": "web", "text": "web: parado"})
    if 3 <= m <= 26:
        out.append({"key": "memory:", "kind": "memory", "app": "", "text": "Memória em 95% de uso"})
    if 7 <= m <= 8 or 24 <= m <= 39:
        out.append({"key": "smart:S9", "kind": "smart", "app": "", "text": "Disco sdb: o SMART prevê falha"})
    return out


def rodar(caminho):
    store = History(caminho)
    tracker = alerts.Tracker(store, T0)
    saida = []
    for m in range(RODADAS):
        now = T0 + 60 * m
        conds = condicoes(m)
        send = tracker.step(conds, SETTINGS, now)
        if send:
            tracker.mark_sent(send, now)
        exclusao = None
        if m in EXCLUSOES:
            keys, indices, tudo = EXCLUSOES[m]
            visiveis = store.alerts(100)
            ids = [visiveis[i]["id"] if i < len(visiveis) else i for i in indices]
            tracker.delete(keys, ids, tudo)
            exclusao = {"keys": keys, "ids": ids, "all": tudo}
        agora = [{"key": c["key"], "kind": c["kind"], "app": c["app"], "text": c["text"],
                  "since": history.iso(tracker.since(c["key"]) or now)} for c in conds]
        saida.append({
            "condicoes": conds,
            "envios": [c["key"] for c in send],
            "exclusao": exclusao,
            "alertas": [a for a in agora if not tracker.hidden(a["key"])],
            "historico": store.alerts(100),
        })
    return saida


def main():
    with tempfile.TemporaryDirectory() as pasta:
        rodadas = rodar(Path(pasta) / "history.db")
    fixture = {"t0": T0, "settings": SETTINGS, "rodadas": rodadas}
    destino = RAIZ / "tests" / "fixtures" / "alertas_excluir_casos.json"
    destino.write_text(json.dumps(fixture, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{destino}: {len(rodadas)} rodadas")


if __name__ == "__main__":
    main()
