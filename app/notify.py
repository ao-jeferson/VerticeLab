"""Canais de notificação: ntfy, Telegram, MQTT e Push (Web Push).

Config em <dados>/notifications.json, permissão 600. Segredos nunca voltam para a tela:
a API devolve só se já existem. Cada envio com falha entra no log de atividade.
"""
from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import httpx

DATA_DIR = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
CONFIG_FILE = DATA_DIR / "notifications.json"
VAPID_CLAIMS = {"sub": "mailto:admin@verticelab.local"}
_lock = threading.Lock()

CHANNELS = ("ntfy", "telegram", "mqtt", "push")
SECRETS = ("bot_token", "password", "token")
NTFY_TOPIC_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _default() -> dict:
    return {
        "ntfy": {"enabled": False, "server": "https://ntfy.sh", "topic": "", "token": "", "priority": 4, "click_url": ""},
        "telegram": {"enabled": False, "bot_token": "", "chat_id": "", "message_thread_id": "", "silent": False},
        "mqtt": {"enabled": False, "host": "", "port": 1883, "topic": "verticelab/alerts", "username": "", "password": ""},
        "push": {"enabled": False, "vapid_private": "", "vapid_public": "", "subscriptions": []},
    }


def _read() -> dict:
    cfg = _default()
    if CONFIG_FILE.exists():
        stored = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        for name in CHANNELS:
            cfg[name].update(stored.get(name, {}))
    return cfg


def _write(cfg: dict) -> None:
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=2)
    tmp.replace(CONFIG_FILE)


def public_view() -> dict:
    """Configuração sem segredos: só indica se cada segredo está preenchido."""
    cfg = _read()
    nt, tg, mq, pu = cfg["ntfy"], cfg["telegram"], cfg["mqtt"], cfg["push"]
    return {
        "ntfy": {"enabled": nt["enabled"], "server": nt["server"], "topic": nt["topic"], "has_token": bool(nt["token"]),
                 "priority": nt.get("priority", 4), "click_url": nt.get("click_url", "")},
        "telegram": {"enabled": tg["enabled"], "chat_id": tg["chat_id"], "has_token": bool(tg["bot_token"]),
                     "message_thread_id": tg.get("message_thread_id", ""), "silent": bool(tg.get("silent"))},
        "mqtt": {"enabled": mq["enabled"], "host": mq["host"], "port": mq["port"], "topic": mq["topic"],
                 "username": mq["username"], "has_password": bool(mq["password"])},
        "push": {"enabled": pu["enabled"], "subscriptions": len(pu["subscriptions"]),
                 "vapid_public": pu["vapid_public"]},
    }


def update_channel(name: str, values: dict) -> None:
    if name not in CHANNELS:
        raise ValueError("Canal desconhecido.")
    if name == "ntfy":
        _check_ntfy(values)
    if name == "telegram":
        _check_telegram(values)
    with _lock:
        cfg = _read()
        target = cfg[name]
        if name == "ntfy" and values.get("server") and values["server"].strip() != target["server"]:
            target["token"] = ""  # O token salvo é do servidor antigo: não vai para o novo.
        for key, value in values.items():
            if key in ("subscriptions", "vapid_private", "vapid_public") and name == "push":
                continue  # push só muda por inscrição e pela chave gerada
            if value is None or (isinstance(value, str) and value.strip() == "" and key in SECRETS):
                continue  # campo de segredo vazio: mantém o valor salvo
            target[key] = value.strip() if isinstance(value, str) else value
        _write(cfg)


def _check_ntfy(values: dict) -> None:
    server, topic = values.get("server"), values.get("topic")
    if server is not None and not re.match(r"^https?://[^\s/?#@]+$", server.strip().rstrip("/")):
        raise ValueError("Servidor do ntfy: use um endereço como https://ntfy.sh, sem o tópico.")
    if topic and not NTFY_TOPIC_RE.match(topic.strip()):
        raise ValueError("Tópico do ntfy: até 64 letras, números, traço ou underline.")
    priority = values.get("priority")
    if priority is not None and priority not in (1, 2, 3, 4, 5):
        raise ValueError("Prioridade do ntfy: use um número de 1 a 5.")
    click = (values.get("click_url") or "").strip()
    if click and not re.match(r"^https?://[^\s]+$", click):
        raise ValueError("Link do ntfy: use um endereço http ou https completo.")


def _check_telegram(values: dict) -> None:
    chat = str(values.get("chat_id") or "").strip()
    if chat and not re.fullmatch(r"-?\d+|@[A-Za-z0-9_]{5,}", chat):
        raise ValueError("Chat ID do Telegram: use o número do chat ou @nome_do_canal.")
    thread = str(values.get("message_thread_id") or "").strip()
    if thread and not thread.isdigit():
        raise ValueError("Tópico do Telegram: use só o número do tópico (message_thread_id).")


def ensure_vapid() -> dict:
    """Gera o par de chaves VAPID na primeira vez e devolve a chave pública para o navegador."""
    from py_vapid import Vapid02
    from cryptography.hazmat.primitives import serialization

    with _lock:
        cfg = _read()
        if not cfg["push"]["vapid_private"]:
            v = Vapid02()
            v.generate_keys()
            pem = v.private_pem().decode("utf-8")
            raw = v.public_key.public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
            )
            cfg["push"]["vapid_private"] = pem
            cfg["push"]["vapid_public"] = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
            _write(cfg)
    return _read()["push"]["vapid_public"]


def add_push_subscription(sub: dict) -> None:
    if not isinstance(sub, dict) or not sub.get("endpoint"):
        raise ValueError("Inscrição de push inválida.")
    with _lock:
        cfg = _read()
        subs = [s for s in cfg["push"]["subscriptions"] if s.get("endpoint") != sub["endpoint"]]
        subs.append(sub)
        cfg["push"]["subscriptions"] = subs
        _write(cfg)


def _send_ntfy(cfg: dict, text: str) -> None:
    if not cfg["topic"]:
        raise ValueError("ntfy sem tópico.")
    payload = {"topic": cfg["topic"], "title": "VerticeLab", "message": text, "tags": ["warning"],
               "priority": int(cfg.get("priority") or 4)}
    if (cfg.get("click_url") or "").strip():
        payload["click"] = cfg["click_url"].strip()
    r = httpx.post(
        cfg["server"].rstrip("/"),
        json=payload,
        headers={"Authorization": f"Bearer {cfg['token']}"} if cfg["token"] else {},
        timeout=10,
    )
    if r.status_code != 200:
        reason = {401: "token recusado", 403: "sem permissão para o tópico", 429: "limite de envios atingido"}.get(r.status_code)
        detail = ""
        try:
            detail = str((r.json() or {}).get("error") or "")[:160]
        except Exception:
            pass
        raise RuntimeError(f"ntfy respondeu HTTP {r.status_code}" + (f" ({reason})" if reason else "")
                           + (f": {detail}" if detail else ""))


def _send_telegram(cfg: dict, text: str) -> None:
    if not cfg["bot_token"] or not cfg["chat_id"]:
        raise ValueError("Telegram sem token do bot ou chat_id.")
    payload = {"chat_id": cfg["chat_id"], "text": text[:4096],
               "disable_notification": bool(cfg.get("silent")),
               "link_preview_options": {"is_disabled": True}}
    thread = str(cfg.get("message_thread_id") or "").strip()
    if thread:
        payload["message_thread_id"] = int(thread)
    r = httpx.post(
        f"{os.getenv('VERTICELAB_TELEGRAM_API', 'https://api.telegram.org').rstrip('/')}/bot{cfg['bot_token']}/sendMessage",
        json=payload,
        timeout=10,
    )
    if r.status_code != 200:
        detail = ""
        try:
            body = r.json() or {}
            detail = str(body.get("description") or "")[:200]
            retry = ((body.get("parameters") or {}).get("retry_after"))
            if retry:
                detail += f" (tente de novo em {retry} s)"
        except Exception:
            pass
        raise RuntimeError(f"Telegram respondeu HTTP {r.status_code}" + (f": {detail}" if detail else ""))


def _send_mqtt(cfg: dict, text: str) -> None:
    import paho.mqtt.publish as mqtt_publish

    if not cfg["host"]:
        raise ValueError("MQTT sem endereço do broker.")
    auth = {"username": cfg["username"], "password": cfg["password"]} if cfg["username"] else None
    # paho.publish.single não tem prazo: um broker que aceita a conexão e não responde prenderia o laço de alertas.
    # Roda o envio numa thread daemon e desiste após 10 s. Thread daemon não trava o encerramento do painel.
    import threading

    erro: list[BaseException] = []

    def _publica() -> None:
        try:
            mqtt_publish.single(cfg["topic"], payload=text, hostname=cfg["host"], port=int(cfg["port"]), auth=auth)
        except BaseException as exc:  # noqa: BLE001 - repassa qualquer falha ao chamador
            erro.append(exc)

    envio = threading.Thread(target=_publica, daemon=True, name="mqtt-envio")
    envio.start()
    envio.join(timeout=10)
    if envio.is_alive():
        raise RuntimeError("MQTT não respondeu em 10 s.")
    if erro:
        raise erro[0]


def _send_push(cfg: dict, text: str) -> None:
    from py_vapid import Vapid02
    from pywebpush import webpush, WebPushException

    if not cfg["vapid_private"]:
        raise ValueError("Push sem chaves VAPID.")
    # A chave guardada é PEM; o pywebpush, recebendo string, tenta lê-la como
    # DER em base64 e quebra. Entrega o objeto já lido do PEM.
    vapid = Vapid02.from_pem(cfg["vapid_private"].encode("utf-8"))
    payload = json.dumps({"title": "VerticeLab", "body": text})
    dead = []
    for sub in cfg["subscriptions"]:
        try:
            webpush(subscription_info=sub, data=payload, vapid_private_key=vapid, vapid_claims=dict(VAPID_CLAIMS))
        except WebPushException as exc:
            # 404/410: o navegador cancelou a inscrição.
            if getattr(exc, "response", None) is not None and exc.response.status_code in (404, 410):
                dead.append(sub.get("endpoint"))
    if dead:
        with _lock:
            cfg_now = _read()
            cfg_now["push"]["subscriptions"] = [s for s in cfg_now["push"]["subscriptions"] if s.get("endpoint") not in dead]
            _write(cfg_now)


SENDERS: dict[str, Callable[[dict, str], None]] = {
    "ntfy": _send_ntfy,
    "telegram": _send_telegram,
    "mqtt": _send_mqtt,
    "push": _send_push,
}


def send(channel: str, text: str, on_error: Optional[Callable[[str, str], None]] = None) -> bool:
    """Envia pelo canal. Só envia se o canal estiver ligado. Retorna True se enviou."""
    cfg = _read()[channel]
    if not cfg.get("enabled"):
        return False
    try:
        SENDERS[channel](cfg, text)
        return True
    except Exception as exc:
        if on_error:
            on_error(channel, str(exc))
        return False


def send_test(channel: str) -> None:
    """Envio de teste: ignora 'enabled' para permitir testar antes de ligar."""
    if channel not in CHANNELS:
        raise ValueError("Canal desconhecido.")
    cfg = _read()[channel]
    SENDERS[channel](cfg, "Teste de notificação do VerticeLab.")


def dispatch_all(text: str, on_error: Optional[Callable[[str, str], None]] = None) -> bool:
    """Envia por todos os canais ligados. False só quando havia canal ligado e nenhum conseguiu."""
    failed = []

    def failure(channel: str, error: str) -> None:
        failed.append(channel)
        if on_error:
            on_error(channel, error)

    sent = [send(name, text, failure) for name in CHANNELS]
    return any(sent) or not failed
