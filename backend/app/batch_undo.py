"""A single, short-lived undo record for the local index service."""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass
from typing import Literal


BatchField = Literal["starred", "tags"]
Value = int | dict[int, str]
UNDO_SECONDS = 60


@dataclass
class State:
    # An index row can be reused after a new file replaces the old one at the same path.
    identity: tuple[str, int, float, str]
    value: Value


def snapshot(conn: sqlite3.Connection, ids: list[int], field: BatchField) -> dict[int, State]:
    """Track the indexed file and the affected field, leaving unrelated edits alone."""
    values: dict[int, State] = {}
    sources: dict[str, str] = {}
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        slots = ",".join("?" for _ in chunk)
        rows = conn.execute(
            f"SELECT id, file_key, size, mtime, quick_hash, starred FROM active_entries WHERE id IN ({slots})",
            chunk,
        )
        for eid, key, size, mtime, fingerprint, star in rows:
            values[eid] = State((key, size, mtime, fingerprint), star if field == "starred" else {})
        if field == "tags":
            for eid, tid, source in conn.execute(
                f"SELECT entry_id, tag_id, source FROM entry_tags WHERE entry_id IN ({slots})", chunk
            ):
                state = values.get(eid)
                if state and isinstance(state.value, dict):
                    # A 5,000 x 200 batch can otherwise retain a million duplicate strings.
                    state.value[tid] = sources.setdefault(source, source)
    return values


@dataclass
class BatchUndo:
    field: BatchField
    changes: dict[int, tuple[Value, State]]
    token: str
    expires: float

    @classmethod
    def capture(cls, conn: sqlite3.Connection, field: BatchField, before: dict[int, State]) -> BatchUndo:
        after = snapshot(conn, list(before), field)
        changes = {eid: (old.value, after[eid]) for eid, old in before.items() if after[eid] != old}
        return cls(field, changes, secrets.token_urlsafe(24), time.monotonic() + UNDO_SECONDS)

    def restore(self, conn: sqlite3.Connection) -> int:
        current = snapshot(conn, list(self.changes), self.field)
        known_tags = {row[0] for row in conn.execute("SELECT id FROM tags")} if self.field == "tags" else set()
        restored = 0
        for eid, (old, expected) in self.changes.items():
            # Another tab or a scan may have updated this entry since the batch.
            if current.get(eid) != expected:
                continue
            if isinstance(old, int):
                conn.execute("UPDATE entries SET starred = ? WHERE id = ?", (old, eid))
            else:
                if not old.keys() <= known_tags:
                    continue
                conn.execute("DELETE FROM entry_tags WHERE entry_id = ?", (eid,))
                conn.executemany(
                    "INSERT INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, ?)",
                    ((eid, tid, source) for tid, source in old.items()),
                )
            restored += 1
        return restored
