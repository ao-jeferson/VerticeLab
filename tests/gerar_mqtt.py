"""Gera tests/fixtures/mqtt_casos.json a partir do envio MQTT de app/notify.py (paho, publish.single).

O Python é a referência: o fixture guarda o tópico, o texto, o endereço e a autenticação que ele passa
ao paho, ou o erro. Rust (backend-rs/src/notify.rs) e Python leem o mesmo arquivo.
"""
import json
import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import notify  # noqa: E402

CASOS = [
    {"nome": "sem usuário", "cfg": {"enabled": True, "host": "broker.exemplo.lan", "port": 1883,
                                   "topic": "verticelab/alerts", "username": "", "password": ""},
     "texto": "Disco sda1 em 91% de uso (/)"},
    {"nome": "com usuário e senha", "cfg": {"enabled": True, "host": "10.0.0.5", "port": 1884,
                                           "topic": "casa/avisos", "username": "casa", "password": "segredo-teste"},
     "texto": "Processador a 82,5 °C"},
    {"nome": "sem endereço do broker", "cfg": {"enabled": True, "host": "", "port": 1883,
                                             "topic": "verticelab/alerts", "username": "", "password": ""},
     "texto": "x"},
]


def rodar(caso):
    import paho.mqtt.publish as mqtt_publish  # noqa: F401  (o módulo precisa existir para o patch)
    capturado = {}

    def falso_single(topic, **kw):
        capturado.update(topic=topic, payload=kw["payload"], hostname=kw["hostname"], port=kw["port"],
                         auth=kw["auth"], timeout=kw["timeout"])

    with mock.patch("paho.mqtt.publish.single", side_effect=falso_single):
        try:
            notify._send_mqtt(caso["cfg"], caso["texto"])
        except ValueError as exc:
            return {"erro": str(exc)}
    return capturado


if __name__ == "__main__":
    saida = [{**caso, "esperado": rodar(caso)} for caso in CASOS]
    destino = RAIZ / "tests" / "fixtures" / "mqtt_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(saida)} casos em {destino}")
