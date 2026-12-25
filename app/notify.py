"""Canais de notificação: Telegram, MQTT e Push (Web Push).

Config em <dados>/notifications.json, permissão 600. Segredos nunca voltam para a tela:
a API devolve só se já existem. Cada envio com falha entra no log de atividade.
"""
import base64
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import httpx

DATA_DIR = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab"))
CONFIG_FILE = DATA_DIR / "notifications.json"
VAPID_CLAIMS = {"sub": "mailto:admin@verticelab.local"}
_lock = threading.Lock()

CHANNELS = ("telegram", "mqtt", "push")


def _default() -> dict:
    return {
        "telegram": {"enabled": False, "bot_token": "", "chat_id": ""},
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
    tg, mq, pu = cfg["telegram"], cfg["mqtt"], cfg["push"]
    return {
        "telegram": {"enabled": tg["enabled"], "chat_id": tg["chat_id"], "has_token": bool(tg["bot_token"])},
        "mqtt": {"enabled": mq["enabled"], "host": mq["host"], "port": mq["port"], "topic": mq["topic"],
                 "username": mq["username"], "has_password": bool(mq["password"])},
        "push": {"enabled": pu["enabled"], "subscriptions": len(pu["subscriptions"]),
                 "vapid_public": pu["vapid_public"]},
    }


def update_channel(name: str, values: dict) -> None:
    if name not in CHANNELS:
        raise ValueError("Canal desconhecido.")
    with _lock:
        cfg = _read()
        target = cfg[name]
        for key, value in values.items():
            if key in ("subscriptions", "vapid_private", "vapid_public") and name == "push":
                continue  # push só muda por inscrição e pela chave gerada
            if value is None or (isinstance(value, str) and value.strip() == "" and key in ("bot_token", "password")):
                continue  # campo de segredo vazio: mantém o valor salvo
            target[key] = value.strip() if isinstance(value, str) else value
        _write(cfg)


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


def _send_telegram(cfg: dict, text: str) -> None:
    if not cfg["bot_token"] or not cfg["chat_id"]:
        raise ValueError("Telegram sem token do bot ou chat_id.")
    r = httpx.post(
        f"https://api.telegram.org/bot{cfg['bot_token']}/sendMessage",
        json={"chat_id": cfg["chat_id"], "text": text},
        timeout=10,
    )
    if r.status_code != 200:
        raise RuntimeError(f"Telegram respondeu HTTP {r.status_code}")


def _send_mqtt(cfg: dict, text: str) -> None:
    import paho.mqtt.publish as mqtt_publish

    if not cfg["host"]:
        raise ValueError("MQTT sem endereço do broker.")
    auth = {"username": cfg["username"], "password": cfg["password"]} if cfg["username"] else None
    mqtt_publish.single(cfg["topic"], payload=text, hostname=cfg["host"], port=int(cfg["port"]), auth=auth, timeout=10)


def _send_push(cfg: dict, text: str) -> None:
    from pywebpush import webpush, WebPushException

    if not cfg["vapid_private"]:
        raise ValueError("Push sem chaves VAPID.")
    payload = json.dumps({"title": "VerticeLab", "body": text})
    dead = []
    for sub in cfg["subscriptions"]:
        try:
            webpush(subscription_info=sub, data=payload, vapid_private_key=cfg["vapid_private"], vapid_claims=dict(VAPID_CLAIMS))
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


def dispatch_all(text: str, on_error: Optional[Callable[[str, str], None]] = None) -> None:
    for name in CHANNELS:
        send(name, text, on_error)
