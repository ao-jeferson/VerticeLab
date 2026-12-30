"""Gera tests/fixtures/notificacao_ntfy_casos.json a partir do envio ntfy de app/notify.py.

O Python é a referência: o fixture guarda a URL, o corpo JSON e os cabeçalhos que ele manda,
ou o erro que ele levanta. Rust (backend-rs/src/notify.rs) e Python leem o mesmo arquivo.
"""
import json
import sys
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "app"))
import notify  # noqa: E402

CASOS = [
    {"nome": "envio sem token", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan/", "topic": "alertas", "token": ""},
     "texto": "Disco sda1 em 91% de uso (/)", "status": 200},
    {"nome": "envio com token", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan", "topic": "casa_1", "token": "tk-teste"},
     "texto": "Processador a 82,5 °C", "status": 200},
    {"nome": "token recusado", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan", "topic": "casa", "token": "x"},
     "texto": "Memória em 95% de uso", "status": 401},
    {"nome": "sem permissão", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan", "topic": "casa", "token": ""},
     "texto": "x", "status": 403},
    {"nome": "limite de envios", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan", "topic": "casa", "token": ""},
     "texto": "x", "status": 429},
    {"nome": "erro sem motivo", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan", "topic": "casa", "token": ""},
     "texto": "x", "status": 500},
    {"nome": "sem tópico", "cfg": {"enabled": True, "server": "https://ntfy.exemplo.lan", "topic": "", "token": ""},
     "texto": "x", "status": 200},
]


class _Resposta:
    def __init__(self, status):
        self.status_code = status


def rodar(caso):
    capturado = {}

    def falso_post(url, **kw):
        capturado.update(url=url, json=kw["json"], headers=kw.get("headers", {}), timeout=kw["timeout"])
        return _Resposta(caso["status"])

    with mock.patch.object(notify.httpx, "post", side_effect=falso_post):
        try:
            notify._send_ntfy(caso["cfg"], caso["texto"])
        except (ValueError, RuntimeError) as exc:
            if not capturado:
                return {"erro": str(exc)}
            return {"erro": str(exc), "url": capturado["url"], "json": capturado["json"], "headers": capturado["headers"]}
    return {"url": capturado["url"], "json": capturado["json"], "headers": capturado["headers"]}


if __name__ == "__main__":
    saida = [{**caso, "esperado": rodar(caso)} for caso in CASOS]
    destino = RAIZ / "tests" / "fixtures" / "notificacao_ntfy_casos.json"
    destino.write_text(json.dumps(saida, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(saida)} casos em {destino}")
