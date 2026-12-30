"""Gera tests/fixtures/comparacao_laco_casos.json: 600 rodadas do laço, com as fontes, pelo caminho do Python.

Cada rodada parte das entradas brutas (tests/fixtures/entradas_laco_casos.json, de gerar_entradas_laco), passa
pelo alerts.compose (mesmo código que o _alert_conditions do painel) e pelo Tracker. Registra o que sai e os
tipos não lidos. O Rust (backend-rs/src/alertas_estado.rs, comparacao_tests) roda as mesmas rodadas e tem de bater.
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "tests"))
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
import app_backup  # noqa: E402
import gerar_entradas_laco  # noqa: E402
from history import History  # noqa: E402


def rodar():
    envios_por_rodada = []
    with tempfile.TemporaryDirectory() as pasta:
        store = History(Path(pasta) / "history.db")
        tracker = alerts.Tracker(store, gerar_entradas_laco.T0)
        for entrada in gerar_entradas_laco.rodadas():
            agora = entrada["agora"]
            alertas_backup = app_backup.alerts_de_texto(entrada["backup_estado"])
            encontrados, nao_lidos, _ = alerts.compose(entrada, store, alertas_backup, agora, fresh=True)
            envio = tracker.step(encontrados, entrada["configuracao"], agora, list(nao_lidos))
            if envio:
                tracker.mark_sent(envio, agora)
            envios_por_rodada.append({"minuto": entrada["minuto"],
                                      "envios": [c["key"] for c in envio],
                                      "nao_lidos": list(nao_lidos)})
    return envios_por_rodada


if __name__ == "__main__":
    saida = rodar()
    destino = RAIZ / "tests" / "fixtures" / "comparacao_laco_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False) + "\n", encoding="utf-8")
    total = sum(len(r["envios"]) for r in saida)
    print(f"{len(saida)} rodadas, {total} avisos enviados em {destino}")
    print({r["minuto"]: r["envios"] for r in saida if r["envios"]})
