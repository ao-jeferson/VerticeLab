"""Histórico do painel em SQLite, no volume de dados: sobrevive a reinícios e se limpa sozinho.

SQLite, e não o Postgres da configuração, porque é local ao processo, não gasta memória
parado e continua funcionando se o banco do assistente estiver fora do ar.
"""

import os
import sqlite3
import threading
import time
from pathlib import Path

DB_FILE = Path(os.getenv("VERTICELAB_DATA_DIR", "/var/lib/verticelab")) / "history.db"
DAY = 86400
ACTIVITY_DAYS = 90
ACTIVITY_MAX = 5000

_SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL
);
"""


def iso(ts: float) -> str:
    # Com fuso: o container roda em UTC, e cada tela mostra o horário local de quem olha.
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


class History:
    def __init__(self, path: Path):
        self._lock = threading.RLock()
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._open(path)
        except sqlite3.DatabaseError as exc:
            if isinstance(exc, sqlite3.OperationalError):
                raise
            # Arquivo corrompido (queda de energia, disco ruim): guarda uma cópia e recomeça.
            print(f"[historico] arquivo ilegível, recomeçando: {exc}", flush=True)
            path.replace(path.with_suffix(".corrompido"))
            for extra in ("-wal", "-shm"):
                path.with_name(path.name + extra).unlink(missing_ok=True)
            self._open(path)

    def _open(self, path: Path) -> None:
        # Autocommit: cada gravação é uma instrução só. O que precisa de várias usa `with self._db`.
        self._db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        os.chmod(path, 0o600)
        self._db.execute("PRAGMA auto_vacuum=INCREMENTAL")
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=NORMAL")
        if self._db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("quick_check falhou")
        self._db.executescript(_SCHEMA)

    def _run(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def add_activity(self, action: str, detail: str, now: float | None = None) -> None:
        self._run("INSERT INTO activity (ts, action, detail) VALUES (?, ?, ?)", (int(now or time.time()), action, detail))

    def activity(self, limit: int = 30, before: int | None = None, search: str = "",
                 action: str = "", hide: tuple[str, ...] = ()) -> list[dict]:
        """Do mais novo para o mais antigo. before é o id do último item já recebido."""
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
        rows = self._run(f"SELECT * FROM activity WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, limit))
        return [{"id": r["id"], "time": iso(r["ts"]), "action": r["action"], "detail": r["detail"]} for r in rows]

    def prune(self, now: float | None = None) -> None:
        now = now or time.time()
        self._run("DELETE FROM activity WHERE ts < ? OR id <= (SELECT max(id) FROM activity) - ?",
                  (now - ACTIVITY_DAYS * DAY, ACTIVITY_MAX))
        self._run("PRAGMA incremental_vacuum")

    def clear(self) -> None:
        self._run("DELETE FROM activity")
