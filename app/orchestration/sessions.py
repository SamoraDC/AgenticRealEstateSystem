"""Conversations saved in SQLite, so that a restart does not make the agents forget."""

import time
from collections.abc import Callable

from app.data import Database

from .state import ConversationState


class SessionStore:
    """Saves the whole state of a conversation under an id that cannot be guessed."""

    def __init__(
        self, database: Database, ttl_hours: int, clock: Callable[[], float] = time.time
    ) -> None:
        self._database = database
        self._ttl = ttl_hours * 3600
        self._clock = clock

    def save(self, state: ConversationState) -> None:
        """Save a conversation and forget the ones that expired."""
        now = self._clock()
        with self._database.transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO sessions VALUES (?, ?, ?)",
                (state.session_id, state.model_dump_json(), now),
            )
            db.execute("DELETE FROM sessions WHERE updated_at < ?", (now - self._ttl,))

    def load(self, session_id: str) -> ConversationState | None:
        """Return a conversation, or None if it does not exist or expired."""
        with self._database.transaction() as db:
            row = db.execute(
                "SELECT state FROM sessions WHERE id = ? AND updated_at >= ?",
                (session_id, self._clock() - self._ttl),
            ).fetchone()
        return ConversationState.model_validate_json(row["state"]) if row else None

    def delete(self, session_id: str) -> bool:
        """Forget a conversation. Return whether it existed."""
        with self._database.transaction() as db:
            return db.execute("DELETE FROM sessions WHERE id = ?", (session_id,)).rowcount > 0

    def count(self) -> int:
        """Return how many conversations are saved."""
        with self._database.transaction() as db:
            return int(db.execute("SELECT COUNT(*) AS n FROM sessions").fetchone()["n"])
