"""Paridade do laço de alertas: o Python repete a linha do tempo de tests/fixtures/laco_alertas_casos.json.

Também reinicia o Tracker no meio do alerta aberto (como um reinício do painel) e confere que não reenvia.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
sys.path.insert(0, str(RAIZ / "tests"))
import alerts  # noqa: E402
from history import History  # noqa: E402
from gerar_laco_alertas import rodar, condicoes, unread, SETTINGS, T0, HANDOVER, RODADAS  # noqa: E402

FIXTURE = json.loads((RAIZ / "tests" / "fixtures" / "laco_alertas_casos.json").read_text(encoding="utf-8"))


class ParidadeDoLaco(unittest.TestCase):
    def test_linha_do_tempo_bate_com_o_fixture(self):
        with tempfile.TemporaryDirectory() as pasta:
            envios, _ = rodar(Path(pasta) / "history.db")
        self.assertEqual(envios, FIXTURE["envios"])

    def test_reinicio_no_meio_do_alerta_nao_reenvia(self):
        import base64
        with tempfile.TemporaryDirectory() as pasta:
            caminho = Path(pasta) / "history.db"
            caminho.write_bytes(base64.b64decode(FIXTURE["banco_na_rodada_handover"]))
            store = History(caminho)
            tracker = alerts.Tracker(store, T0 + 60 * (HANDOVER + 1))
            envios = []
            for m in range(HANDOVER + 1, RODADAS):
                now = T0 + 60 * m
                send = tracker.step(condicoes(m), SETTINGS, now, unread(m))
                if send:
                    tracker.mark_sent(send, now)
                envios.append([c["key"] for c in send])
        self.assertEqual(envios, FIXTURE["envios"][HANDOVER + 1:])


if __name__ == "__main__":
    unittest.main()
