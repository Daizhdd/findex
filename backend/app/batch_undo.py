"""A single, short-lived undo record for the local index service."""
from __future__ import annotations

import secrets
import sqlite3
import time
from dataclasses import dataclass
from typing import Literal

from .pinyin import build_search_pinyin


BatchField = Literal["starred", "tags", "note", "annotations"]


@dataclass
class Annotations:
    starred: int
    note: str
    tags: dict[int, str]


Value = int | str | dict[int, str] | Annotations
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
            f"SELECT id, file_key, size, mtime, quick_hash, starred, note FROM active_entries WHERE id IN ({slots})",
            chunk,
        )
        for eid, key, size, mtime, fingerprint, star, note in rows:
            if field == "starred":
                val: Value = star
            elif field == "note":
                val = note or ""
            elif field == "annotations":
                val = Annotations(star, note or "", {})
            else:
                val = {}
            values[eid] = State((key, size, mtime, fingerprint), val)
        if field in ("tags", "annotations"):
            for eid, tid, source in conn.execute(
                f"SELECT entry_id, tag_id, source FROM entry_tags WHERE entry_id IN ({slots})", chunk
            ):
                state = values.get(eid)
                if state:
                    tags = state.value.tags if isinstance(state.value, Annotations) else state.value
                    assert isinstance(tags, dict)
                    # A 5,000 x 200 batch can otherwise retain a million duplicate strings.
                    tags[tid] = sources.setdefault(source, source)
    return values


@dataclass
class BatchUndo:
    field: BatchField
    changes: dict[int, tuple[Value, State]]
    token: str
    expires: float
    created_tags: tuple[tuple[int, str, str], ...] = ()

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
            if self.field == "starred" and isinstance(old, int):
                conn.execute("UPDATE entries SET starred = ? WHERE id = ?", (old, eid))
            elif isinstance(old, Annotations) and isinstance(expected.value, Annotations):
                # The importer only adds assignments. Do not rewrite older tag sources.
                for tid in expected.value.tags.keys() - old.tags.keys():
                    conn.execute("DELETE FROM entry_tags WHERE entry_id=? AND tag_id=?", (eid,tid))
                if old.starred != expected.value.starred:
                    conn.execute("UPDATE entries SET starred=? WHERE id=?", (old.starred,eid))
                if old.note != expected.value.note:
                    row = conn.execute("SELECT name,rel_path FROM entries WHERE id=?", (eid,)).fetchone()
                    conn.execute("UPDATE entries SET note=?,pinyin_full=?,pinyin_abbr=? WHERE id=?",
                                 (old.note,*build_search_pinyin(*row,old.note),eid))
            elif self.field == "note" and isinstance(old, str):
                row = conn.execute(
                    "SELECT name, rel_path FROM active_entries WHERE id = ?", (eid,)
                ).fetchone()
                if not row:
                    continue
                py_full, py_abbr = build_search_pinyin(row[0], row[1], old)
                conn.execute(
                    "UPDATE entries SET note = ?, pinyin_full = ?, pinyin_abbr = ? WHERE id = ?",
                    (old, py_full, py_abbr, eid),
                )
            elif isinstance(old, dict):
                if not old.keys() <= known_tags:
                    continue
                conn.execute("DELETE FROM entry_tags WHERE entry_id = ?", (eid,))
                conn.executemany(
                    "INSERT INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, ?)",
                    ((eid, tid, source) for tid, source in old.items()),
                )
            else:
                continue
            restored += 1
        if self.created_tags:
            # Avoid empty tags after reverting an import, without removing any
            # subsequently reused, renamed or recolored tag.
            conn.executemany("""
                DELETE FROM tags WHERE id=? AND name=? AND color=?
                AND NOT EXISTS (SELECT 1 FROM entry_tags et WHERE et.tag_id=tags.id)
                AND NOT EXISTS (SELECT 1 FROM auto_tag_rules r WHERE r.tag_id=tags.id)
                AND NOT EXISTS (SELECT 1 FROM auto_tag_routes a WHERE a.tag_id=tags.id)
                AND NOT EXISTS (SELECT 1 FROM saved_searches s
                                WHERE json_extract(s.params, '$.tag_id')=tags.id)
                AND NOT EXISTS (SELECT 1 FROM smart_collections c,
                                json_each(c.rules_json, '$.tag_names') n WHERE n.value=tags.name)
            """, self.created_tags)
        return restored
