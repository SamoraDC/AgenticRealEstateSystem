"""SQLite file with the sessions, the visits and the RentCast cache."""

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id          TEXT PRIMARY KEY,
    state       TEXT NOT NULL,
    updated_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS visits (
    id           TEXT PRIMARY KEY,
    property_id  TEXT NOT NULL,
    starts_at    TEXT NOT NULL,
    status       TEXT NOT NULL,
    payload      TEXT NOT NULL
);
-- Two people cannot hold the same hour of the same property.
CREATE UNIQUE INDEX IF NOT EXISTS visits_active_slot
    ON visits (property_id, starts_at) WHERE status != 'cancelled';

CREATE TABLE IF NOT EXISTS rentcast_queries (
    query       TEXT PRIMARY KEY,
    complete    INTEGER NOT NULL,
    ids         TEXT NOT NULL,
    fetched_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rentcast_listings (
    id          TEXT PRIMARY KEY,
    payload     TEXT NOT NULL,
    fetched_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS rentcast_usage (
    month     TEXT PRIMARY KEY,
    requests  INTEGER NOT NULL
);
"""


class Database:
    """One connection shared by the process.

    Every statement here takes well under a millisecond, so the async code calls it directly.
    """

    def __init__(self, path: Path | str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            path, check_same_thread=False, isolation_level=None, timeout=10
        )
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = NORMAL")
        self._connection.executescript(_SCHEMA)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run statements that are saved together, or not at all.

        A transaction opened inside another one is part of it.
        """
        with self._lock:
            if self._connection.in_transaction:
                yield self._connection
                return
            self._connection.execute("BEGIN IMMEDIATE")
            try:
                yield self._connection
            except BaseException:
                self._connection.execute("ROLLBACK")
                raise
            self._connection.execute("COMMIT")

    def close(self) -> None:
        """Close the file."""
        with self._lock:
            self._connection.close()
