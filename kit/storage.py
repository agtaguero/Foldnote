"""Connection-per-operation SQLite storage. All timestamps are UTC epoch seconds."""
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DAY = 86400
PERIOD = 30 * DAY
PLANS = {
    "free": {"price": 0, "quota": 10},
    "pro": {"price": 2900, "quota": 300},
}


def now():
    return int(time.time())


def database_path():
    return Path(os.environ.get("DB_PATH", ROOT / "data" / "app.db"))


@contextmanager
def db(*, write=False):
    conn = sqlite3.connect(database_path(), timeout=8, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    conn = sqlite3.connect(path, timeout=8)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript((ROOT / "kit" / "schema.sql").read_text(encoding="utf8"))
    finally:
        conn.close()


def refresh(conn, uid):
    """Lazy rollover. Bonus credits survive plan changes and period boundaries."""
    stamp = now()
    conn.execute("""
        UPDATE users SET plan='free', remaining=?, period_end=period_end+
          (1+((?-period_end)/?))*?
        WHERE id=? AND period_end <= ?
    """, (PLANS["free"]["quota"], stamp, PERIOD, PERIOD, uid, stamp))
    return conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()


def user_view(row):
    data = {key: row[key] for key in (
        "id", "email", "role", "disabled", "plan", "period_end", "remaining", "bonus", "created"
    )}
    data.update(quota=PLANS[row["plan"]]["quota"], balance=row["bonus"] + row["remaining"])
    return data
