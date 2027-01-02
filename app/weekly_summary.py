"""Resumo semanal do servidor, enviado pelos canais de aviso (ntfy, Telegram, MQTT, push).

Sai uma vez por semana, na primeira verificação de segunda-feira a partir das 8h. O envio acontece
pelo mesmo caminho dos alertas, então quem já recebe avisos recebe o resumo sem configurar nada.
"""

from __future__ import annotations
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

SENT_FILE = Path("/var/lib/verticelab/weekly-summary.json")
SEND_HOUR = 8
WEEK = timedelta(days=7)


def week_key(now: datetime) -> str:
    year, week, _ = now.isocalendar()
    return f"{year}-W{week:02d}"


def due(now: datetime, last_key: Optional[str]) -> bool:
    """Segunda a partir das 8h, e ainda não enviado nesta semana."""
    return now.weekday() == 0 and now.hour >= SEND_HOUR and last_key != week_key(now)


def last_sent(path: Path = SENT_FILE) -> Optional[str]:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("week")
    except (FileNotFoundError, ValueError, AttributeError):
        return None


def mark_sent(now: datetime, path: Path = SENT_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps({"week": week_key(now)}), encoding="utf-8")
    tmp.replace(path)


def _value(value: float, unit: str) -> str:
    if unit == " B/s":
        for scale, name in ((1e9, "GB/s"), (1e6, "MB/s"), (1e3, "KB/s")):
            if value >= scale:
                return f"{value / scale:.1f} {name}".replace(".", ",")
        return f"{value:.0f} B/s"
    return f"{value:g}{unit}"


def _line(label: str, series: Optional[dict], unit: str) -> Optional[str]:
    if not series or "avg" not in series:
        return None
    return f"{label}: média {_value(series['avg'], unit)}, pico {_value(series['max'], unit)}"


def build(series: dict, alerts: list[dict], uptime_seconds: float, now: datetime) -> str:
    """Texto do resumo com a semana que termina agora. Sem dados, a linha simplesmente não sai."""
    days, hours = int(uptime_seconds // 86400), int(uptime_seconds % 86400 // 3600)
    lines = [
        f"Resumo do servidor, semana {week_key(now)}",
        f"Ligado há {days} dias e {hours} horas.",
    ]
    for label, key, unit in (
        ("Processador", "cpu", "%"), ("Memória", "memory", "%"), ("Swap", "swap", "%"),
        ("Disco", "io", " B/s"), ("Temperatura", "temp", " °C"),
    ):
        line = _line(label, series.get(key), unit)
        if line:
            lines.append(line)
    cutoff = now - WEEK
    recent = [a for a in alerts if _when(a["started"]) and _when(a["started"]) >= cutoff]
    lines.append(f"Avisos na semana: {len(recent)}." if recent else "Nenhum aviso na semana.")
    return "\n".join(lines)


def _when(started: str) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(started)
    except (TypeError, ValueError):
        return None
