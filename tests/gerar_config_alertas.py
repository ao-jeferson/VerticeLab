"""Gera tests/fixtures/config_alertas_casos.json com os leitores reais do Python.

Ajustes do alerta (alerts.Settings.read) e canais (notify._read) lidos de arquivos temporários.
Os segredos dos casos são de teste, sem valor real.
Uso: python3 tests/gerar_config_alertas.py
"""
import json
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import alerts  # noqa: E402
import notify  # noqa: E402

CASOS = [
    {"nome": "sem arquivos", "alertas": None, "notificacoes": None},
    {"nome": "arquivos vazios", "alertas": "{}", "notificacoes": "{}"},
    {"nome": "ajustes parciais",
     "alertas": json.dumps({"limits": {"disk": 70}, "quiet": {"enabled": True, "start": "23:00"},
                            "wait_minutes": 5, "muted": {"wiki": 0}}),
     "notificacoes": None},
    {"nome": "canais ligados",
     "alertas": None,
     "notificacoes": json.dumps({"ntfy": {"enabled": True, "topic": "vl-teste"},
                                 "telegram": {"enabled": True, "bot_token": "123:ABC-teste", "chat_id": "-100"},
                                 "mqtt": {"enabled": True, "host": "broker.teste", "port": 1884}})},
]


def gera() -> list[dict]:
    saida = []
    with tempfile.TemporaryDirectory() as pasta:
        pasta = Path(pasta)
        for caso in CASOS:
            alertas_path = pasta / "alerts.json"
            notif_path = pasta / "notifications.json"
            for path, texto in ((alertas_path, caso["alertas"]), (notif_path, caso["notificacoes"])):
                if path.exists():
                    path.unlink()
                if texto is not None:
                    path.write_text(texto, encoding="utf-8")
            ajustes = alerts.Settings(alertas_path).read()
            notify.CONFIG_FILE = notif_path
            canais = notify._read()
            saida.append({"nome": caso["nome"], "alertas": caso["alertas"], "notificacoes": caso["notificacoes"],
                          "ajustes": ajustes, "canais": canais})
    return saida


if __name__ == "__main__":
    destino = RAIZ / "tests" / "fixtures" / "config_alertas_casos.json"
    destino.write_text(json.dumps(gera(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{destino} gravado")
