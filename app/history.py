"""Histórico do painel em SQLite, no volume de dados: sobrevive a reinícios e se limpa sozinho.

SQLite, e não o Postgres da configuração, porque é local ao processo, não gasta memória
parado e continua funcionando se o banco do assistente estiver fora do ar.
"""
from __future__ import annotations


from __future__ import annotations
import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

DB_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "history.db"
DAY = 86400
ACTIVITY_DAYS = 90
ACTIVITY_MAX = 5000
ALERT_DAYS = 90
ALERT_MAX = 2000
SAMPLE_DAYS = 31  # os gráficos mostram até 30
SMART_DAYS = 730  # muda raramente, e o que importa é a tendência de anos

_SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL,
    kind TEXT NOT NULL,
    app TEXT NOT NULL,
    text TEXT NOT NULL,
    started INTEGER NOT NULL,
    ended INTEGER,
    notified INTEGER,
    hidden INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS alerts_key ON alerts (key, notified);
CREATE TABLE IF NOT EXISTS smart_last (disk TEXT PRIMARY KEY, reading TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS smart_log (
    ts INTEGER NOT NULL,
    disk TEXT NOT NULL,
    text TEXT NOT NULL,
    worse INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS series (id INTEGER PRIMARY KEY, scope TEXT NOT NULL, metric TEXT NOT NULL, UNIQUE (scope, metric));
CREATE TABLE IF NOT EXISTS samples (
    series INTEGER NOT NULL,
    ts INTEGER NOT NULL,
    secs REAL NOT NULL,
    lo REAL NOT NULL,
    total REAL NOT NULL,
    hi REAL NOT NULL,
    PRIMARY KEY (series, ts)
) WITHOUT ROWID;
"""


def iso(ts: float) -> str:
    # Com fuso: o container roda em UTC, e cada tela mostra o horário local de quem olha.
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class History:
    def __init__(self, path: Path):
        self._lock = threading.RLock()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except (PermissionError, OSError) as exc:
            print(f"[historico] sem acesso ao diretório {path.parent}, guardando só na memória: {exc}", flush=True)
            self._open(None)
            self.add_activity("histórico", "sem acesso ao disco: o que acontecer agora só fica guardado até o painel reiniciar")
            return
        try:
            self._open(path)
        except sqlite3.DatabaseError as exc:
            if isinstance(exc, sqlite3.OperationalError):
                # Disco cheio ou só leitura: o painel precisa abrir assim mesmo, até para resolver isso.
                print(f"[historico] não abriu o arquivo, guardando só na memória: {exc}", flush=True)
                self._open(None)
                self.add_activity("histórico", "sem espaço ou sem acesso ao disco: o que acontecer agora só fica guardado até o painel reiniciar")
                return
            # Arquivo corrompido (queda de energia, disco ruim): guarda uma cópia e recomeça.
            print(f"[historico] arquivo ilegível, recomeçando: {exc}", flush=True)
            path.replace(path.with_suffix(".corrompido"))
            for extra in ("-wal", "-shm"):
                path.with_name(path.name + extra).unlink(missing_ok=True)
            self._open(path)

    def _open(self, path: Path | None) -> None:
        # Autocommit: cada gravação é uma instrução só. O que precisa de várias usa `with self._db`.
        self._db = sqlite3.connect(path or ":memory:", check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        if path:
            os.chmod(path, 0o600)
        self._db.execute("PRAGMA auto_vacuum=INCREMENTAL")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        if self._db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("quick_check falhou")
        self._db.executescript(_SCHEMA)
        # Bancos de antes de o painel excluir alertas.
        if "hidden" not in [row["name"] for row in self._db.execute("PRAGMA table_info(alerts)")]:
            self._db.execute("ALTER TABLE alerts ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")

    def _run(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    @contextmanager
    def _transaction(self):
        with self._lock:
            self._db.execute("BEGIN")
            try:
                yield
                self._db.execute("COMMIT")
            except BaseException:
                if self._db.in_transaction:  # Com o disco cheio, o SQLite já desfez sozinho.
                    self._db.execute("ROLLBACK")
                raise

    def add_activity(self, action: str, detail: str, now: float | None = None) -> None:
        self._run("INSERT INTO activity (ts, action, detail) VALUES (?, ?, ?)", (int(now or time.time()), action, detail))

    def activity(self, limit: int = 30, before: int | None = None, search: str = "",
                 action: str = "", hide: tuple[str, ...] = ()) -> list[dict]:
        """Do mais novo para o mais antigo. before é o id do último item já recebido; limit 0 traz todos."""
        where, args = ["1"], []
        if before:
            where.append("id < ?")
            args.append(before)
        if search:
            where.append("instr(lower(action || ' ' || detail), lower(?)) > 0")
            args.append(search)
        if action:
            where.append("action = ?")
            args.append(action)
        if hide:
            where.append(f"action NOT IN ({','.join('?' * len(hide))})")
            args.extend(hide)
        rows = self._run(f"SELECT * FROM activity WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, limit or -1))
        return [{"id": r["id"], "time": iso(r["ts"]), "action": r["action"], "detail": r["detail"]} for r in rows]

    # ---------- alertas (regras em alerts.py) ----------

    def open_alerts(self) -> list[dict]:
        return [dict(r) for r in self._run("SELECT * FROM alerts WHERE ended IS NULL")]

    def open_alert(self, condition: dict, started: float) -> int:
        return self._run("INSERT INTO alerts (key, kind, app, text, started) VALUES (?, ?, ?, ?, ?) RETURNING id",
                         (condition["key"], condition["kind"], condition["app"], condition["text"], int(started)))[0]["id"]

    def update_alert(self, alert_id: int, text: str) -> None:
        self._run("UPDATE alerts SET text = ? WHERE id = ? AND text <> ?", (text, alert_id, text))

    def close_alert(self, alert_id: int, ended: float) -> None:
        self._run("UPDATE alerts SET ended = ? WHERE id = ?", (int(ended), alert_id))

    def last_notified(self, key: str) -> float | None:
        return self._run("SELECT max(notified) AS at FROM alerts WHERE key = ?", (key,))[0]["at"]

    def mark_notified(self, alert_id: int, now: float) -> None:
        self._run("UPDATE alerts SET notified = ? WHERE id = ?", (int(now), alert_id))

    def alerts(self, limit: int = 30, before: int | None = None) -> list[dict]:
        rows = self._run("SELECT * FROM alerts WHERE hidden = 0 AND (? IS NULL OR id < ?) ORDER BY id DESC LIMIT ?",
                         (before, before, limit or -1))
        return [{"id": r["id"], "kind": r["kind"], "app": r["app"], "text": r["text"], "started": iso(r["started"]),
                 "ended": iso(r["ended"]) if r["ended"] else None, "notified": bool(r["notified"])} for r in rows]

    def hide_alerts(self, ids: list[int] | None = None) -> None:
        """Tira do histórico; None tira todos. A linha fica até vencer: o intervalo entre avisos do mesmo problema depende dela."""
        if ids is None:
            self._run("UPDATE alerts SET hidden = 1 WHERE hidden = 0")
        else:
            self._run("UPDATE alerts SET hidden = 1 WHERE id IN (SELECT value FROM json_each(?))", (json.dumps(ids),))

    # ---------- SMART: só o que mudou ----------

    def smart_last(self, disk: str) -> dict | None:
        rows = self._run("SELECT reading FROM smart_last WHERE disk = ?", (disk,))
        return json.loads(rows[0]["reading"]) if rows else None

    def save_smart(self, disk: str, reading: dict, change: str = "", worse: bool = False, now: float = 0) -> None:
        """Leitura e mudança juntas: gravar só a mudança a repetiria na próxima leitura."""
        with self._transaction():
            if change:
                self._db.execute("INSERT INTO smart_log VALUES (?, ?, ?, ?)", (int(now), disk, change, worse))
            self._db.execute("INSERT INTO smart_last VALUES (?, ?) ON CONFLICT (disk) DO UPDATE SET reading = excluded.reading",
                             (disk, json.dumps(reading)))

    def smart_log(self) -> list[dict]:
        return [dict(r) for r in self._run("SELECT * FROM smart_log ORDER BY ts DESC, rowid DESC LIMIT 200")]

    # ---------- métricas (regras em metrics.py) ----------

    def add_samples(self, rows: list[tuple]) -> None:
        """rows: (escopo, métrica, instante, segundos, mínimo, soma, pico). Bloco já gravado é somado."""
        with self._transaction():
            self._db.executemany("INSERT OR IGNORE INTO series (scope, metric) VALUES (?, ?)", {r[:2] for r in rows})
            self._db.executemany(
                "INSERT INTO samples SELECT id, ?3, ?4, ?5, ?6, ?7 FROM series WHERE scope = ?1 AND metric = ?2 "
                "ON CONFLICT (series, ts) DO UPDATE SET secs = secs + excluded.secs, lo = min(lo, excluded.lo), "
                "total = total + excluded.total, hi = max(hi, excluded.hi)", rows)

    def samples(self, scope: str, start: int, step: int) -> list[sqlite3.Row]:
        return self._run(
            "SELECT metric, ts / ?3 * ?3 AS t, sum(secs) AS secs, min(lo) AS lo, sum(total) AS total, max(hi) AS hi "
            "FROM samples JOIN series ON series.id = samples.series "
            "WHERE scope = ?1 AND ts >= ?2 GROUP BY metric, t ORDER BY metric, t", (scope, start, step))

    def sample_totals(self, start: int, scope: str | None = None) -> list[sqlite3.Row]:
        return self._run(
            "SELECT scope, metric, sum(secs) AS secs, min(lo) AS lo, sum(total) AS total, max(hi) AS hi "
            "FROM samples JOIN series ON series.id = samples.series "
            "WHERE ts >= ?1 AND (?2 IS NULL OR scope = ?2) GROUP BY series.id", (start, scope))

    # ---------- limpeza ----------

    def prune(self, now: float | None = None) -> None:
        now = now or time.time()
        self._run("DELETE FROM activity WHERE ts < ? OR id <= (SELECT max(id) FROM activity) - ?",
                  (now - ACTIVITY_DAYS * DAY, ACTIVITY_MAX))
        self._run("DELETE FROM alerts WHERE ended IS NOT NULL AND (started < ? OR id <= (SELECT max(id) FROM alerts) - ?)",
                  (now - ALERT_DAYS * DAY, ALERT_MAX))
        self._run("DELETE FROM samples WHERE ts < ?", (now - SAMPLE_DAYS * DAY,))
        self._run("DELETE FROM series WHERE NOT EXISTS (SELECT 1 FROM samples WHERE series = series.id)")
        self._run("DELETE FROM smart_log WHERE ts < ?", (now - SMART_DAYS * DAY,))
        self._run("PRAGMA incremental_vacuum")

    def clear(self) -> None:
        for table in ("activity", "alerts", "smart_last", "smart_log", "samples", "series"):
            self._run(f"DELETE FROM {table}")
