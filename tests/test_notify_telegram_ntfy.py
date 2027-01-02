"""Telegram (tópico, silencioso, erro legível) e ntfy (prioridade, link, erro)."""
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import notify  # noqa: E402


class Resp:
    def __init__(self, status, body=None):
        self.status_code = status
        self._body = body or {}

    def json(self):
        return self._body


def test_telegram_topico_silencioso_e_sem_preview():
    cap = {}
    def post(url, **kw):
        cap.update(url=url, json=kw["json"])
        return Resp(200)
    cfg = {"bot_token": "1:x", "chat_id": "-100", "message_thread_id": "42", "silent": True}
    with mock.patch.object(notify.httpx, "post", side_effect=post):
        notify._send_telegram(cfg, "oi")
    assert cap["json"]["message_thread_id"] == 42
    assert cap["json"]["disable_notification"] is True
    assert cap["json"]["link_preview_options"] == {"is_disabled": True}


def test_telegram_erro_mostra_descricao_e_retry():
    cfg = {"bot_token": "1:x", "chat_id": "-100"}
    body = {"description": "Too Many Requests", "parameters": {"retry_after": 7}}
    with mock.patch.object(notify.httpx, "post", return_value=Resp(429, body)):
        try:
            notify._send_telegram(cfg, "oi")
            raise AssertionError("devia falhar")
        except RuntimeError as exc:
            assert "429" in str(exc) and "Too Many Requests" in str(exc) and "7 s" in str(exc)


def test_ntfy_prioridade_link_e_erro():
    cap = {}
    def post(url, **kw):
        cap.update(json=kw["json"])
        return Resp(200)
    cfg = {"server": "https://ntfy.exemplo", "topic": "casa", "token": "", "priority": 5,
           "click_url": "https://painel.exemplo/alertas"}
    with mock.patch.object(notify.httpx, "post", side_effect=post):
        notify._send_ntfy(cfg, "disco cheio")
    assert cap["json"]["priority"] == 5
    assert cap["json"]["click"] == "https://painel.exemplo/alertas"
    with mock.patch.object(notify.httpx, "post", return_value=Resp(403, {"error": "forbidden"})):
        try:
            notify._send_ntfy(cfg, "x")
            raise AssertionError("devia falhar")
        except RuntimeError as exc:
            assert "forbidden" in str(exc)


def test_validacao():
    for fn, values in [
        (notify._check_ntfy, {"priority": 9}),
        (notify._check_ntfy, {"click_url": "painel"}),
        (notify._check_telegram, {"chat_id": "abc!"}),
        (notify._check_telegram, {"message_thread_id": "x"}),
    ]:
        try:
            fn(values)
            raise AssertionError(values)
        except ValueError:
            pass
    notify._check_telegram({"chat_id": "@canal_casa", "message_thread_id": "3"})
