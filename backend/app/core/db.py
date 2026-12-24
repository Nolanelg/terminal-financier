"""SQLite storage (single local file, WAL mode).

SQLite is the right fit for a single-user desktop terminal: zero administration,
transactional, trivially backed up (copy ``data/terminal.db``). Access goes through
this module only, so moving to PostgreSQL later means re-implementing this layer.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    stored_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
    namespace TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (namespace, key)
);
CREATE TABLE IF NOT EXISTS portfolios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    base_currency TEXT NOT NULL DEFAULT 'EUR',
    benchmark TEXT NOT NULL DEFAULT 'URTH',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    portfolio_id INTEGER NOT NULL REFERENCES portfolios(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('BUY','SELL','DIVIDEND','DEPOSIT','WITHDRAWAL','FEE')),
    quantity REAL NOT NULL DEFAULT 0,
    price REAL NOT NULL DEFAULT 0,
    fees REAL NOT NULL DEFAULT 0,
    currency TEXT NOT NULL DEFAULT 'USD',
    asset_class TEXT,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_tx_portfolio ON transactions(portfolio_id, date);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    symbol TEXT,
    params TEXT NOT NULL DEFAULT '{}',
    label TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    repeat INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    last_checked TEXT,
    last_triggered TEXT
);
CREATE TABLE IF NOT EXISTS alert_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    alert_id INTEGER REFERENCES alerts(id) ON DELETE SET NULL,
    kind TEXT NOT NULL,
    symbol TEXT,
    message TEXT NOT NULL,
    value REAL,
    triggered_at TEXT NOT NULL DEFAULT (datetime('now')),
    seen INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    layout TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# One snapshot per day, final: the two triggers refuse to change or to replace a line that is already there.
HISTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_snapshots (
    day TEXT PRIMARY KEY,
    taken_at TEXT NOT NULL,
    missing INTEGER NOT NULL DEFAULT 0,
    data TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS daily_snapshots_no_change BEFORE UPDATE ON daily_snapshots
BEGIN SELECT RAISE(ABORT, 'a daily snapshot is final'); END;
CREATE TRIGGER IF NOT EXISTS daily_snapshots_no_replace BEFORE INSERT ON daily_snapshots
WHEN EXISTS (SELECT 1 FROM daily_snapshots WHERE day = NEW.day)
BEGIN SELECT RAISE(ABORT, 'a daily snapshot is final'); END;
"""


class Database:
    def __init__(self, path: Path | str):
        self.path = str(path)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA + HISTORY_SCHEMA)

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self._conn.execute("BEGIN")
            try:
                yield self._conn
                self._conn.execute("COMMIT")
            except Exception:
                self._conn.execute("ROLLBACK")
                raise

    def query(self, sql: str, params: tuple | dict = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple | dict = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params: tuple | dict = ()) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params)
            return cur.lastrowid if cur.lastrowid else cur.rowcount

    # --- key/value helpers (settings, watchlists, saved screens...) ---
    def kv_get(self, ns: str, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM kv WHERE namespace=? AND key=?", (ns, key))
        return json.loads(row["value"]) if row else default

    def kv_set(self, ns: str, key: str, value: Any) -> None:
        self.execute(
            "INSERT INTO kv(namespace,key,value,updated_at) VALUES(?,?,?,datetime('now')) "
            "ON CONFLICT(namespace,key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (ns, key, json.dumps(value)),
        )

    def kv_list(self, ns: str) -> dict[str, Any]:
        return {r["key"]: json.loads(r["value"]) for r in self.query("SELECT key,value FROM kv WHERE namespace=?", (ns,))}

    def kv_delete(self, ns: str, key: str) -> None:
        self.execute("DELETE FROM kv WHERE namespace=? AND key=?", (ns, key))

    def close(self) -> None:
        self._conn.close()


_db: Database | None = None


def get_db() -> Database:
    global _db
    if _db is None:
        from app.config import get_settings

        _db = Database(get_settings().db_path)
    return _db


def set_db(db: Database | None) -> None:
    """Used by tests to inject an in-memory database."""
    global _db
    _db = db
