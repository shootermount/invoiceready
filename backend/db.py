"""SQLite storage. One short transaction per operation, one writer at a time."""
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS customers (
  customer_id TEXT PRIMARY KEY, name_en TEXT, name_ar TEXT, trn TEXT, tin TEXT, country_code TEXT,
  emirate TEXT, city TEXT, address TEXT, email TEXT, merged_into TEXT);
CREATE TABLE IF NOT EXISTS invoices (
  id INTEGER PRIMARY KEY, invoice_number TEXT, customer_id TEXT NOT NULL REFERENCES customers,
  issue_date TEXT, currency TEXT, subtotal TEXT, vat TEXT, total TEXT);
CREATE INDEX IF NOT EXISTS ix_inv ON invoices(customer_id);
CREATE TABLE IF NOT EXISTS issues (
  id INTEGER PRIMARY KEY, customer_id TEXT, entity_type TEXT, entity_id TEXT, field TEXT, code TEXT,
  message TEXT, value TEXT, status TEXT DEFAULT 'open', created_at TEXT, resolved_at TEXT);
CREATE INDEX IF NOT EXISTS ix_iss ON issues(customer_id, status);
CREATE TABLE IF NOT EXISTS cases (
  customer_id TEXT PRIMARY KEY, status TEXT, attempts INTEGER DEFAULT 0, note TEXT DEFAULT '',
  updated_at TEXT);
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, customer_id TEXT, direction TEXT, kind TEXT, body_en TEXT, body_ar TEXT,
  status TEXT, source TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS changes (
  id INTEGER PRIMARY KEY, customer_id TEXT, entity_type TEXT, entity_id TEXT, field TEXT,
  old_value TEXT, new_value TEXT, source TEXT, status TEXT, created_at TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS duplicates (
  id INTEGER PRIMARY KEY, a_id TEXT, b_id TEXT, probability REAL, rapidfuzz REAL, suggested_survivor TEXT,
  status TEXT DEFAULT 'pending', survivor TEXT, decided_at TEXT);
CREATE TABLE IF NOT EXISTS journal (
  id INTEGER PRIMARY KEY, ts TEXT, actor TEXT, action TEXT, customer_id TEXT, details TEXT);
CREATE TABLE IF NOT EXISTS simulated_inbox (customer_id TEXT PRIMARY KEY, script TEXT);
"""
TABLES = ["meta", "customers", "invoices", "issues", "cases", "messages", "changes", "duplicates",
          "journal", "simulated_inbox"]
_lock = threading.RLock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    return con


def init() -> None:
    with _lock:
        con = _connect()
        con.executescript(SCHEMA)
        con.close()


@contextmanager
def tx():
    """Write transaction: commits on success, rolls everything back on error."""
    with _lock:
        con = _connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()


@contextmanager
def read():
    con = _connect()
    try:
        yield con
    finally:
        con.close()


def rows(con, sql: str, *args) -> list[dict]:
    return [dict(r) for r in con.execute(sql, args)]


def one(con, sql: str, *args) -> dict | None:
    r = con.execute(sql, args).fetchone()
    return dict(r) if r else None


def log(con, actor: str, action: str, details: str = "", customer_id: str | None = None) -> None:
    con.execute("INSERT INTO journal (ts, actor, action, customer_id, details) VALUES (?,?,?,?,?)",
                (now(), actor, action, customer_id, details))


def clear(con) -> None:
    for t in TABLES:
        con.execute(f"DELETE FROM {t}")
