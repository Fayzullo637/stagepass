"""
SQLite3 Relational Database Access Layer (Equivalent to IDbConnectionFactory / Dapper).
Guarantees PRAGMA foreign_keys = ON and WAL journaling on every connection.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from backend.core.config import settings


@contextmanager
def get_db(isolation_level: Optional[str] = "") -> Iterator[sqlite3.Connection]:
    """
    Yields a SQLite3 connection with PRAGMA foreign_keys = ON and Row factory.
    Pass isolation_level=None for explicit BEGIN IMMEDIATE / SAVEPOINT / ROLLBACK / COMMIT control.
    """
    conn = sqlite3.connect(str(settings.DB_PATH), timeout=15, isolation_level=isolation_level)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
    finally:
        conn.close()


def init_db_pragmas() -> None:
    """Enables Write-Ahead Logging (WAL) once on startup for better read/write concurrency."""
    if not settings.DB_PATH.exists():
        return
    conn = sqlite3.connect(str(settings.DB_PATH), timeout=15)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
    finally:
        conn.close()


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]
