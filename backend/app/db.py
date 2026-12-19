from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from weakref import WeakValueDictionary

from .batch_undo import BatchField, BatchUndo, UNDO_SECONDS, snapshot
from .config import DB_PATH, DEFAULT_SMART_COLLECTIONS
from .pinyin import build_search_pinyin, normalize_query_tokens, to_pinyin_abbr, to_pinyin_full


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS mounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    fold_projects INTEGER NOT NULL DEFAULT 1,
    ignore_patterns TEXT NOT NULL DEFAULT '[]',
    last_scanned_at REAL,
    file_count INTEGER NOT NULL DEFAULT 0,
    project_count INTEGER NOT NULL DEFAULT 0,
    total_size INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mount_id INTEGER NOT NULL,
    path TEXT NOT NULL UNIQUE,
    rel_path TEXT NOT NULL,
    parent_dir TEXT NOT NULL,
    name TEXT NOT NULL,
    ext TEXT NOT NULL DEFAULT '',
    is_project INTEGER NOT NULL DEFAULT 0,
    project_type TEXT NOT NULL DEFAULT '',
    project_file_count INTEGER NOT NULL DEFAULT 0,
    category TEXT NOT NULL DEFAULT 'other',
    size INTEGER NOT NULL DEFAULT 0,
    mtime REAL NOT NULL DEFAULT 0,
    ctime REAL NOT NULL DEFAULT 0,
    quick_hash TEXT NOT NULL DEFAULT '',
    full_hash TEXT NOT NULL DEFAULT '',
    starred INTEGER NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    pinyin_full TEXT NOT NULL DEFAULT '',
    pinyin_abbr TEXT NOT NULL DEFAULT '',
    indexed_at REAL NOT NULL,
    FOREIGN KEY (mount_id) REFERENCES mounts(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_entries_mount ON entries(mount_id);
CREATE INDEX IF NOT EXISTS idx_entries_category ON entries(category);
CREATE INDEX IF NOT EXISTS idx_entries_ext ON entries(ext);
CREATE INDEX IF NOT EXISTS idx_entries_mtime ON entries(mtime DESC);
CREATE INDEX IF NOT EXISTS idx_entries_size ON entries(size DESC);
CREATE INDEX IF NOT EXISTS idx_entries_quick_hash ON entries(quick_hash);
CREATE INDEX IF NOT EXISTS idx_entries_full_hash ON entries(full_hash);
CREATE INDEX IF NOT EXISTS idx_entries_name ON entries(name);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL DEFAULT '#C85A32',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS entry_tags (
    entry_id INTEGER NOT NULL,
    tag_id INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'manual',
    PRIMARY KEY (entry_id, tag_id),
    FOREIGN KEY (entry_id) REFERENCES entries(id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_entry_tags_tag ON entry_tags(tag_id, entry_id);

CREATE TABLE IF NOT EXISTS smart_collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    icon TEXT NOT NULL DEFAULT 'layers',
    description TEXT NOT NULL DEFAULT '',
    rules_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    message TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_activity_created ON activity_logs(created_at DESC);
"""


def _overlap(path: Path, existing: str) -> bool:
    # Path comparison follows Windows drive/UNC and case-folding rules on Windows.
    other = Path(existing).resolve()
    return path.is_relative_to(other) or other.is_relative_to(path)


VALID_SYNC_MODES = ("realtime", "interval", "manual")
FTS5_STATEMENTS: tuple[str, ...] = (
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS entries_fts USING fts5(
        name,
        rel_path,
        note,
        pinyin_full,
        pinyin_abbr,
        content='entries',
        content_rowid='id',
        tokenize='trigram'
    )
    """,
    """
    CREATE TRIGGER IF NOT EXISTS entries_fts_ai AFTER INSERT ON entries BEGIN
        INSERT INTO entries_fts(rowid, name, rel_path, note, pinyin_full, pinyin_abbr)
        VALUES (new.id, new.name, new.rel_path, new.note, new.pinyin_full, new.pinyin_abbr);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS entries_fts_ad AFTER DELETE ON entries BEGIN
        INSERT INTO entries_fts(entries_fts, rowid, name, rel_path, note, pinyin_full, pinyin_abbr)
        VALUES ('delete', old.id, old.name, old.rel_path, old.note, old.pinyin_full, old.pinyin_abbr);
    END
    """,
    """
    CREATE TRIGGER IF NOT EXISTS entries_fts_au AFTER UPDATE OF name, rel_path, note, pinyin_full, pinyin_abbr ON entries BEGIN
        INSERT INTO entries_fts(entries_fts, rowid, name, rel_path, note, pinyin_full, pinyin_abbr)
        VALUES ('delete', old.id, old.name, old.rel_path, old.note, old.pinyin_full, old.pinyin_abbr);
        INSERT INTO entries_fts(rowid, name, rel_path, note, pinyin_full, pinyin_abbr)
        VALUES (new.id, new.name, new.rel_path, new.note, new.pinyin_full, new.pinyin_abbr);
    END
    """,
)


def _fts5_phrase(token: str) -> str:
    return '"' + token.replace('"', '""') + '"'


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._batch_undo: BatchUndo | None = None
        self._scan_locks: WeakValueDictionary[int, threading.RLock] = WeakValueDictionary()
        self._fts5_enabled = False
        self.init_db()

    def scan_lock(self, mount_id: int) -> threading.RLock:
        """Serialize watcher, HTTP and mount settings changes without locking other mounts."""
        with self._lock:
            return self._scan_locks.setdefault(mount_id, threading.RLock())

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            if self._batch_undo and time.monotonic() >= self._batch_undo.expires:
                self._batch_undo = None
            conn = sqlite3.connect(str(self.db_path), timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA busy_timeout = 5000;")
            conn.execute("PRAGMA synchronous = NORMAL;")
            conn.execute("PRAGMA cache_size = -32768;")
            conn.execute("PRAGMA temp_store = MEMORY;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            # In-place, idempotent migration for existing v0.1 indexes.
            conn.execute("BEGIN IMMEDIATE")
            added_entry_col = False
            for table, changes in (
                (
                    "entries",
                    {
                        "missing_since": "REAL",
                        "file_key": "TEXT NOT NULL DEFAULT ''",
                        "pinyin_full": "TEXT NOT NULL DEFAULT ''",
                        "pinyin_abbr": "TEXT NOT NULL DEFAULT ''",
                    },
                ),
                ("mounts", {
                    "last_scan_attempt_at": "REAL",
                    "scan_error_count": "INTEGER NOT NULL DEFAULT 0",
                    "scan_error": "TEXT NOT NULL DEFAULT ''",
                    "sync_mode": "TEXT NOT NULL DEFAULT 'realtime'",
                    "sync_interval_minutes": "INTEGER NOT NULL DEFAULT 30",
                }),
            ):
                columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                for column, definition in changes.items():
                    if column not in columns:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
                        if table == "entries":
                            added_entry_col = True
            if added_entry_col:
                conn.execute("DROP VIEW IF EXISTS active_entries")
            conn.execute(
                "CREATE VIEW IF NOT EXISTS active_entries AS "
                "SELECT * FROM entries WHERE missing_since IS NULL"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_active_mtime ON entries(missing_since, mtime DESC, id DESC)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_active_mount ON entries(missing_since, mount_id)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_active_cat ON entries(missing_since, category)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_active_ext ON entries(missing_since, ext)"
            )
            # Backfill pinyin columns for legacy rows that do not have them yet.
            stale_py = conn.execute(
                "SELECT id, name, rel_path, note FROM entries WHERE pinyin_full = '' AND name != ''"
            ).fetchall()
            if stale_py:
                conn.executemany(
                    "UPDATE entries SET pinyin_full = ?, pinyin_abbr = ? WHERE id = ?",
                    [
                        (*build_search_pinyin(r["name"], r["rel_path"], r["note"]), r["id"])
                        for r in stale_py
                    ],
                )
            self._init_fts5(conn)
            # Seed default smart collections if empty
            row = conn.execute("SELECT COUNT(*) AS cnt FROM smart_collections").fetchone()
            if row and row["cnt"] == 0:
                now = time.time()
                for item in DEFAULT_SMART_COLLECTIONS:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO smart_collections (name, icon, description, rules_json, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            item["name"],
                            item["icon"],
                            item["description"],
                            json.dumps(item["rules"], ensure_ascii=False),
                            now,
                        ),
                    )

    @property
    def fts5_enabled(self) -> bool:
        return self._fts5_enabled

    def _init_fts5(self, conn: sqlite3.Connection) -> None:
        try:
            existed = (
                conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'entries_fts'"
                ).fetchone()
                is not None
            )
            for stmt in FTS5_STATEMENTS:
                conn.execute(stmt)
            if not existed:
                has_rows = conn.execute("SELECT 1 FROM entries LIMIT 1").fetchone() is not None
                if has_rows:
                    conn.execute("INSERT INTO entries_fts(entries_fts) VALUES('rebuild')")
            self._fts5_enabled = True
        except sqlite3.Error:
            self._fts5_enabled = False

    # ---------- Activity Logs ----------
    def log_activity(self, event_type: str, message: str, detail: str = "") -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO activity_logs (event_type, message, detail, created_at) VALUES (?, ?, ?, ?)",
                (event_type, message, detail, time.time()),
            )
            conn.execute(
                """
                DELETE FROM activity_logs
                WHERE id NOT IN (SELECT id FROM activity_logs ORDER BY id DESC LIMIT 120)
                """
            )

    def list_activities(self, limit: int = 30) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM activity_logs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    # ---------- Mounts ----------
    def list_mounts(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM mounts ORDER BY created_at ASC").fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["enabled"] = bool(d["enabled"])
                d["fold_projects"] = bool(d["fold_projects"])
                d["ignore_patterns"] = json.loads(d["ignore_patterns"] or "[]")
                d["sync_mode"] = d.get("sync_mode") or "realtime"
                d["sync_interval_minutes"] = int(d.get("sync_interval_minutes") or 30)
                result.append(d)
            return result

    def get_mount(self, mount_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            r = conn.execute("SELECT * FROM mounts WHERE id = ?", (mount_id,)).fetchone()
            if not r:
                return None
            d = dict(r)
            d["enabled"] = bool(d["enabled"])
            d["fold_projects"] = bool(d["fold_projects"])
            d["ignore_patterns"] = json.loads(d["ignore_patterns"] or "[]")
            d["sync_mode"] = d.get("sync_mode") or "realtime"
            d["sync_interval_minutes"] = int(d.get("sync_interval_minutes") or 30)
            return d

    def check_mount_overlap(self, mount_id: int, root: Path) -> None:
        # Existing databases may already have overlapping mounts. Do not let either
        # scan silently take ownership of entries belonging to the other.
        for mount in self.list_mounts():
            if mount["id"] != mount_id and _overlap(root, mount["path"]):
                raise OSError(f"挂载目录与「{mount['name']}」重叠，请先处理重复挂载")

    def create_mount(
        self,
        path: str,
        name: str | None = None,
        fold_projects: bool = True,
        ignore_patterns: list[str] | None = None,
        sync_mode: str = "realtime",
        sync_interval_minutes: int = 30,
    ) -> dict[str, Any]:
        norm_path = str(Path(path).resolve())
        display_name = (name or "").strip() or Path(norm_path).name or norm_path
        patterns_json = json.dumps(ignore_patterns or [], ensure_ascii=False)
        mode = sync_mode if sync_mode in VALID_SYNC_MODES else "realtime"
        interval = max(5, min(1440, int(sync_interval_minutes)))
        now = time.time()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for existing in conn.execute("SELECT name, path FROM mounts"):
                if _overlap(Path(norm_path), existing["path"]):
                    raise ValueError(f"与已挂载的「{existing['name']}」相同或存在父子关系")
            cur = conn.execute(
                """
                INSERT INTO mounts (
                    path, name, enabled, fold_projects, ignore_patterns,
                    sync_mode, sync_interval_minutes, created_at
                )
                VALUES (?, ?, 1, ?, ?, ?, ?, ?)
                """,
                (norm_path, display_name, int(fold_projects), patterns_json, mode, interval, now),
            )
            mount_id = cur.lastrowid
        assert mount_id is not None
        self.log_activity("mount_added", f"挂载目录「{display_name}」", norm_path)
        return self.get_mount(int(mount_id))  # type: ignore[return-value]

    def update_mount(self, mount_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {}
        if "name" in fields and fields["name"] is not None:
            allowed["name"] = str(fields["name"]).strip()
        if "enabled" in fields and fields["enabled"] is not None:
            allowed["enabled"] = int(bool(fields["enabled"]))
        if "fold_projects" in fields and fields["fold_projects"] is not None:
            allowed["fold_projects"] = int(bool(fields["fold_projects"]))
        if "ignore_patterns" in fields and fields["ignore_patterns"] is not None:
            allowed["ignore_patterns"] = json.dumps(fields["ignore_patterns"], ensure_ascii=False)
        if "sync_mode" in fields and fields["sync_mode"] is not None:
            mode = str(fields["sync_mode"])
            if mode not in VALID_SYNC_MODES:
                raise ValueError(f"不支持的同步方式：{mode}")
            allowed["sync_mode"] = mode
        if "sync_interval_minutes" in fields and fields["sync_interval_minutes"] is not None:
            allowed["sync_interval_minutes"] = max(5, min(1440, int(fields["sync_interval_minutes"])))
        if not allowed:
            return self.get_mount(mount_id)
        sets = ", ".join(f"{k} = ?" for k in allowed)
        values = list(allowed.values()) + [mount_id]
        with self.scan_lock(mount_id), self.connect() as conn:
            conn.execute(f"UPDATE mounts SET {sets} WHERE id = ?", values)
        return self.get_mount(mount_id)

    def delete_mount(self, mount_id: int) -> bool:
        mount = self.get_mount(mount_id)
        if not mount:
            return False
        with self.scan_lock(mount_id), self.connect() as conn:
            conn.execute("DELETE FROM mounts WHERE id = ?", (mount_id,))
        self.log_activity("mount_removed", f"移除挂载目录「{mount['name']}」", mount["path"])
        return True

    def record_scan_failure(self, mount_id: int, message: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE mounts SET last_scan_attempt_at = ?, scan_error_count = 1, "
                "scan_error = ? WHERE id = ?", (time.time(), message, mount_id),
            )

    # ---------- Entries ----------
    def upsert_entries_for_mount(
        self,
        mount_id: int,
        records: list[dict[str, Any]],
        *,
        error_count: int = 0,
        error: str = "",
        auto_tags: list[tuple[str, list[tuple[str, str]]]] | None = None,
    ) -> tuple[int, int]:
        """Commit visible rows, annotations and accurate active counts together."""
        now = time.time()
        seen_paths = {rec["path"] for rec in records}
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = {
                row["path"]: row for row in conn.execute(
                    "SELECT id, path, file_key, quick_hash, missing_since, note FROM entries WHERE mount_id = ?",
                    (mount_id,),
                )
            }
            # Match only a unique just-disappeared single-link file to a brand
            # new path in the same scan. Never infer identity from a hash alone.
            old_keys = Counter(row["file_key"] for row in existing.values() if row["file_key"])
            new_keys = Counter(r.get("file_key") for r in records if r.get("file_key"))
            moved = {
                row["file_key"]: row for path, row in existing.items()
                if path not in seen_paths and row["missing_since"] is None
                and old_keys[row["file_key"]] == new_keys[row["file_key"]] == 1
            }
            for rec in records:
                old = moved.get(rec.get("file_key"))
                note_val = ""
                if old and rec["path"] not in existing and old["quick_hash"] == rec["quick_hash"]:
                    conn.execute("UPDATE entries SET path = ? WHERE id = ?", (rec["path"], old["id"]))
                    note_val = str(old["note"] or "")
                    del existing[old["path"]]
                elif rec["path"] in existing:
                    note_val = str(existing[rec["path"]]["note"] or "")
                py_full, py_abbr = build_search_pinyin(rec["name"], rec["rel_path"], note_val)
                cur = conn.execute(
                    """
                    INSERT INTO entries (
                        mount_id, path, rel_path, parent_dir, name, ext,
                        is_project, project_type, project_file_count,
                        category, size, mtime, ctime, quick_hash,
                        pinyin_full, pinyin_abbr, indexed_at, file_key
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        missing_since = NULL,
                        file_key = excluded.file_key,
                        rel_path = excluded.rel_path,
                        parent_dir = excluded.parent_dir,
                        name = excluded.name,
                        ext = excluded.ext,
                        is_project = excluded.is_project,
                        project_type = excluded.project_type,
                        project_file_count = excluded.project_file_count,
                        category = excluded.category,
                        size = excluded.size,
                        mtime = excluded.mtime,
                        ctime = excluded.ctime,
                        quick_hash = excluded.quick_hash,
                        full_hash = CASE
                            WHEN entries.size != excluded.size OR entries.mtime != excluded.mtime
                                OR entries.ctime != excluded.ctime OR entries.file_key != excluded.file_key
                                OR entries.quick_hash != excluded.quick_hash OR entries.missing_since IS NOT NULL
                            THEN ''
                            ELSE entries.full_hash
                        END,
                        pinyin_full = excluded.pinyin_full,
                        pinyin_abbr = excluded.pinyin_abbr,
                        indexed_at = excluded.indexed_at
                    WHERE entries.mount_id = excluded.mount_id
                    """,
                    (
                        mount_id,
                        rec["path"],
                        rec["rel_path"],
                        rec["parent_dir"],
                        rec["name"],
                        rec["ext"],
                        int(rec["is_project"]),
                        rec["project_type"],
                        int(rec.get("project_file_count", 0)),
                        rec["category"],
                        int(rec["size"]),
                        float(rec["mtime"]),
                        float(rec["ctime"]),
                        rec.get("quick_hash", ""),
                        py_full,
                        py_abbr,
                        now,
                        rec.get("file_key", ""),
                    ),
                )
                if not cur.rowcount:
                    raise OSError("条目已属于其他挂载目录，已取消本次索引更新")

            hidden = 0
            if not error_count:
                stale = [
                    (now, row["id"]) for path, row in existing.items()
                    if path not in seen_paths and row["missing_since"] is None
                ]
                conn.executemany("UPDATE entries SET missing_since = ? WHERE id = ?", stale)
                hidden = len(stale)
                # Never expire user annotations; allow 30 days for unannotated
                # missing paths to return. Removing a mount still clears its data.
                conn.execute(
                    """
                    DELETE FROM entries
                    WHERE mount_id = ? AND missing_since < ? AND starred = 0 AND note = ''
                    AND NOT EXISTS (
                        SELECT 1 FROM entry_tags WHERE entry_id = entries.id AND source = 'manual'
                    )
                    """, (mount_id, now - 30 * 86400),
                )
            if auto_tags:
                self._apply_auto_tags(conn, mount_id, auto_tags)
            conn.execute(
                """
                UPDATE mounts SET
                    last_scan_attempt_at = ?, scan_error_count = ?, scan_error = ?,
                    last_scanned_at = CASE WHEN ? = 0 THEN ? ELSE last_scanned_at END,
                    (file_count, project_count, total_size) = (
                        SELECT COUNT(*) - COALESCE(SUM(is_project), 0),
                               COALESCE(SUM(is_project), 0), COALESCE(SUM(size), 0)
                        FROM active_entries WHERE mount_id = ?
                    )
                WHERE id = ?
                """, (now, error_count, error, error_count, now, mount_id, mount_id),
            )
        return len(records), hidden

    def _attach_tags(
        self, conn: sqlite3.Connection, entries: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        if not entries:
            return entries
        ids = [e["id"] for e in entries]
        tag_map: dict[int, list[dict[str, Any]]] = {}
        chunk_size = 500
        for i in range(0, len(ids), chunk_size):
            chunk = ids[i : i + chunk_size]
            placeholders = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"""
                SELECT et.entry_id, t.id, t.name, t.color, et.source
                FROM entry_tags et
                JOIN tags t ON t.id = et.tag_id
                WHERE et.entry_id IN ({placeholders})
                ORDER BY t.name ASC
                """,
                chunk,
            ).fetchall()
            for r in rows:
                tag_map.setdefault(r["entry_id"], []).append(
                    {
                        "id": r["id"],
                        "name": r["name"],
                        "color": r["color"],
                        "source": r["source"],
                    }
                )
        for e in entries:
            e["is_project"] = bool(e["is_project"])
            e["starred"] = bool(e["starred"])
            e["tags"] = tag_map.get(e["id"], [])
        return entries

    def get_entries_by_ids(self, entry_ids: list[int]) -> list[dict[str, Any]]:
        unique_ids = list(dict.fromkeys(int(i) for i in entry_ids))
        if not unique_ids:
            return []
        rows_all: list[dict[str, Any]] = []
        with self.connect() as conn:
            for i in range(0, len(unique_ids), 500):
                chunk = unique_ids[i : i + 500]
                ph = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"""
                    SELECT e.*, m.name AS mount_name, m.path AS mount_path
                    FROM active_entries e
                    JOIN mounts m ON m.id = e.mount_id
                    WHERE m.enabled = 1 AND e.id IN ({ph})
                    """,
                    chunk,
                ).fetchall()
                rows_all.extend(dict(r) for r in rows)
            attached = self._attach_tags(conn, rows_all)
        by_id = {item["id"]: item for item in attached}
        return [by_id[eid] for eid in unique_ids if eid in by_id]

    @contextmanager
    def _batch_write(
        self, ids: list[int], field: BatchField, receipt: dict[str, Any] | None
    ) -> Iterator[sqlite3.Connection]:
        # Publish the receipt only after commit, still under the writer lock.
        with self._lock:
            with self.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                before = snapshot(conn, ids, field) if receipt is not None else {}
                yield conn
                undo = BatchUndo.capture(conn, field, before) if before else None
            self._batch_undo = undo if undo and undo.changes else None
            if receipt is not None:
                receipt.update(
                    changed=len(undo.changes) if undo else 0,
                    undo_token=self._batch_undo.token if self._batch_undo else None,
                    undo_seconds=UNDO_SECONDS,
                )

    def undo_batch(self, token: str) -> tuple[int, int]:
        with self._lock:
            undo = self._batch_undo
            if undo and time.monotonic() >= undo.expires:
                self._batch_undo = undo = None
            if not undo or token != undo.token:
                raise ValueError("撤销已过期或已被新的批量操作替代")
            with self.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                restored = undo.restore(conn)
            self._batch_undo = None
        self.log_activity("batch_undo", f"撤销批量操作，已恢复 {restored} 项")
        return restored, len(undo.changes) - restored

    def batch_update_starred(
        self, entry_ids: list[int], starred: bool, *, receipt: dict[str, Any] | None = None
    ) -> int:
        unique_ids = list(dict.fromkeys(int(i) for i in entry_ids))
        if not unique_ids:
            return 0
        updated = 0
        with self._batch_write(unique_ids, "starred", receipt) as conn:
            for i in range(0, len(unique_ids), 500):
                chunk = unique_ids[i : i + 500]
                ph = ",".join("?" for _ in chunk)
                cur = conn.execute(
                    f"UPDATE entries SET starred = ? WHERE id IN ({ph}) AND missing_since IS NULL",
                    [int(starred), *chunk],
                )
                updated += cur.rowcount
        action_label = "批量星标收藏" if starred else "批量取消星标"
        self.log_activity("batch_star", f"{action_label} {updated} 项条目")
        return updated

    def batch_update_tags(
        self, entry_ids: list[int], tag_ids: list[int], mode: str = "add",
        *, receipt: dict[str, Any] | None = None,
    ) -> int:
        unique_eids = list(dict.fromkeys(int(i) for i in entry_ids))
        unique_tids = list(dict.fromkeys(int(i) for i in tag_ids))
        if not unique_eids:
            return 0
        if mode not in ("add", "remove", "replace"):
            raise ValueError(f"Unsupported batch tag mode: {mode}")

        with self._batch_write(unique_eids, "tags", receipt) as conn:
            valid_eids: list[int] = []
            for i in range(0, len(unique_eids), 500):
                chunk = unique_eids[i : i + 500]
                ph = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"SELECT id FROM active_entries WHERE id IN ({ph})", chunk
                ).fetchall()
                valid_eids.extend(int(r["id"]) for r in rows)
            if not valid_eids:
                return 0

            valid_tids: list[int] = []
            if unique_tids:
                for i in range(0, len(unique_tids), 500):
                    chunk = unique_tids[i : i + 500]
                    ph = ",".join("?" for _ in chunk)
                    rows = conn.execute(
                        f"SELECT id FROM tags WHERE id IN ({ph})", chunk
                    ).fetchall()
                    valid_tids.extend(int(r["id"]) for r in rows)

            if receipt is not None and len(valid_tids) != len(unique_tids):
                raise ValueError("部分标签已失效，请刷新后重新选择")
            if mode == "replace":
                if unique_tids and not valid_tids:
                    raise ValueError("指定的标签不存在或已被删除")
                if valid_tids:
                    t_ph = ",".join("?" for _ in valid_tids)
                    for i in range(0, len(valid_eids), 400):
                        chunk = valid_eids[i : i + 400]
                        e_ph = ",".join("?" for _ in chunk)
                        conn.execute(
                            f"DELETE FROM entry_tags WHERE entry_id IN ({e_ph}) AND tag_id NOT IN ({t_ph})",
                            [*chunk, *valid_tids],
                        )
                    conn.executemany(
                        "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'manual')",
                        ((eid, tid) for eid in valid_eids for tid in valid_tids),
                    )
                else:
                    for i in range(0, len(valid_eids), 500):
                        chunk = valid_eids[i : i + 500]
                        ph = ",".join("?" for _ in chunk)
                        conn.execute(f"DELETE FROM entry_tags WHERE entry_id IN ({ph})", chunk)
            elif mode == "add":
                if valid_tids:
                    conn.executemany(
                        "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'manual')",
                        ((eid, tid) for eid in valid_eids for tid in valid_tids),
                    )
            elif mode == "remove":
                if valid_tids:
                    conn.executemany(
                        "DELETE FROM entry_tags WHERE entry_id = ? AND tag_id = ?",
                        ((eid, tid) for eid in valid_eids for tid in valid_tids),
                    )

        mode_label = {"add": "批量追加标签", "remove": "批量移除标签", "replace": "批量覆盖标签"}[mode]
        self.log_activity("batch_tags", f"{mode_label}：影响 {len(valid_eids)} 项条目")
        return len(valid_eids)

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT e.*, m.name AS mount_name, m.path AS mount_path
                FROM active_entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE e.id = ?
                """,
                (entry_id,),
            ).fetchone()
            if not row:
                return None
            items = self._attach_tags(conn, [dict(row)])
            return items[0]

    def update_entry(
        self, entry_id: int, starred: bool | None = None, note: str | None = None
    ) -> dict[str, Any] | None:
        fields: dict[str, Any] = {}
        if starred is not None:
            fields["starred"] = int(starred)
        if note is not None:
            fields["note"] = note
        if fields:
            with self.connect() as conn:
                if note is not None:
                    row = conn.execute(
                        "SELECT name, rel_path FROM active_entries WHERE id = ?", (entry_id,)
                    ).fetchone()
                    if row:
                        py_full, py_abbr = build_search_pinyin(
                            row["name"], row["rel_path"], note
                        )
                        fields["pinyin_full"] = py_full
                        fields["pinyin_abbr"] = py_abbr
                sets = ", ".join(f"{k} = ?" for k in fields)
                conn.execute(
                    f"UPDATE entries SET {sets} WHERE id = ? AND missing_since IS NULL",
                    list(fields.values()) + [entry_id],
                )
        return self.get_entry(entry_id)

    def query_entries(
        self,
        *,
        q: str = "",
        category: str | None = None,
        mount_id: int | None = None,
        tag_id: int | None = None,
        starred: bool | None = None,
        exts: str | None = None,
        min_size: int | None = None,
        max_size: int | None = None,
        modified_after: int | None = None,
        modified_before: int | None = None,
        has_note: bool | None = None,
        has_tags: bool | None = None,
        rules: dict[str, Any] | None = None,
        sort_by: str = "mtime",
        sort_dir: str = "desc",
        limit: int = 120,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where: list[str] = ["m.enabled = 1"]
        params: list[Any] = []

        def literal_pattern(value: str) -> str:
            # Keep LIKE's ASCII case folding, but search user input literally.
            return "%" + value.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"

        if q.strip():
            term = q.strip()
            has_path_or_literal_special = any(ch in term for ch in ("/", "\\", "%", "_", "!", ":"))
            # Explorer's "Copy as path" quotes each filename. A single-line
            # search box may collapse the newlines between adjacent quoted paths.
            quoted = re.findall(r'"([^"]+)"', term) if term.startswith('"') else []
            if (quoted and re.fullmatch(r'(?:"[^"]+"\s*)+', term)
                    and all(re.match(r'^(?:[A-Za-z]:[\\/]|/|\\\\)', path) for path in quoted)):
                paths = list(dict.fromkeys(p.replace("\\", "/") for p in quoted))
                column = "REPLACE(e.path, char(92), '/') COLLATE NOCASE" if os.name == "nt" else "e.path"
                where.append(f"{column} IN (SELECT value FROM json_each(?))")
                params.append(json.dumps(paths, ensure_ascii=False))
            elif len(term) > 8192:
                raise ValueError("搜索内容过长，请缩短关键词或逐行粘贴带双引号的完整路径")
            elif has_path_or_literal_special:
                like = literal_pattern(term)
                path = term.replace("\\", "/")
                # Relative paths are already slash-normalized. Also accept pasted
                # absolute paths without matching the mount prefix for every word.
                path_column = "REPLACE(e.path, char(92), '/')" if "/" in path else "e.rel_path"
                where.append(
                    f"""(
                        e.name LIKE ? ESCAPE '!' OR {path_column} LIKE ? ESCAPE '!'
                        OR e.note LIKE ? ESCAPE '!'
                        OR EXISTS (
                            SELECT 1 FROM entry_tags et2
                            JOIN tags t2 ON t2.id = et2.tag_id
                            WHERE et2.entry_id = e.id AND t2.name LIKE ? ESCAPE '!'
                        )
                    )"""
                )
                params.extend([like, literal_pattern(path), like, like])
            else:
                tokens = list(dict.fromkeys(normalize_query_tokens(term)))
                if len(tokens) > 64:
                    raise ValueError("搜索关键词过多，请减少到 64 个以内")
                with self.connect() as conn:
                    all_tag_rows = conn.execute("SELECT id, name FROM tags").fetchall()
                tag_py_cache = [
                    (int(r["id"]), to_pinyin_full(r["name"]), to_pinyin_abbr(r["name"]))
                    for r in all_tag_rows
                ]
                for tok in tokens:
                    like = literal_pattern(tok)
                    is_pinyin_candidate = tok.isascii() and tok.isalnum()
                    use_fts = self._fts5_enabled and len(tok) >= 3 and "\x00" not in tok
                    if is_pinyin_candidate:
                        matched_tag_ids = [
                            tid
                            for tid, t_full, t_abbr in tag_py_cache
                            if tok in t_full or tok in t_abbr
                        ]
                        tag_py_clause = ""
                        tag_py_params: list[Any] = []
                        if matched_tag_ids:
                            t_ph = ",".join("?" for _ in matched_tag_ids)
                            tag_py_clause = (
                                f" OR EXISTS (SELECT 1 FROM entry_tags et_py "
                                f"WHERE et_py.entry_id = e.id AND et_py.tag_id IN ({t_ph}))"
                            )
                            tag_py_params = matched_tag_ids
                        if use_fts:
                            where.append(
                                f"""(
                                    e.id IN (SELECT rowid FROM entries_fts WHERE entries_fts MATCH ?)
                                    OR EXISTS (
                                        SELECT 1 FROM entry_tags et2
                                        JOIN tags t2 ON t2.id = et2.tag_id
                                        WHERE et2.entry_id = e.id AND t2.name LIKE ? ESCAPE '!'
                                    ){tag_py_clause}
                                )"""
                            )
                            params.extend([_fts5_phrase(tok), like, *tag_py_params])
                        else:
                            py_like = literal_pattern(tok)
                            where.append(
                                f"""(
                                    e.name LIKE ? ESCAPE '!' OR e.rel_path LIKE ? ESCAPE '!'
                                    OR e.note LIKE ? ESCAPE '!'
                                    OR e.pinyin_full LIKE ? ESCAPE '!'
                                    OR e.pinyin_abbr LIKE ? ESCAPE '!'
                                    OR EXISTS (
                                        SELECT 1 FROM entry_tags et2
                                        JOIN tags t2 ON t2.id = et2.tag_id
                                        WHERE et2.entry_id = e.id AND t2.name LIKE ? ESCAPE '!'
                                    ){tag_py_clause}
                                )"""
                            )
                            params.extend([like, like, like, py_like, py_like, like, *tag_py_params])
                    else:
                        if use_fts:
                            fts_cols = "{name rel_path note} : " + _fts5_phrase(tok)
                            where.append(
                                """(
                                    e.id IN (SELECT rowid FROM entries_fts WHERE entries_fts MATCH ?)
                                    OR EXISTS (
                                        SELECT 1 FROM entry_tags et2
                                        JOIN tags t2 ON t2.id = et2.tag_id
                                        WHERE et2.entry_id = e.id AND t2.name LIKE ? ESCAPE '!'
                                    )
                                )"""
                            )
                            params.extend([fts_cols, like])
                        else:
                            where.append(
                                """(
                                    e.name LIKE ? ESCAPE '!' OR e.rel_path LIKE ? ESCAPE '!'
                                    OR e.note LIKE ? ESCAPE '!'
                                    OR EXISTS (
                                        SELECT 1 FROM entry_tags et2
                                        JOIN tags t2 ON t2.id = et2.tag_id
                                        WHERE et2.entry_id = e.id AND t2.name LIKE ? ESCAPE '!'
                                    )
                                )"""
                            )
                            params.extend([like, like, like, like])

        if category:
            where.append("e.category = ?")
            params.append(category)

        if mount_id is not None:
            where.append("e.mount_id = ?")
            params.append(mount_id)

        if tag_id is not None:
            where.append(
                "EXISTS (SELECT 1 FROM entry_tags et WHERE et.entry_id = e.id AND et.tag_id = ?)"
            )
            params.append(tag_id)

        if starred is True:
            where.append("e.starred = 1")

        # Temporary filters intersect collection rules, including constraints on the same field.
        if exts:
            suffixes = ["." + ext for ext in exts.split(",")]
            placeholders = ",".join("?" for _ in suffixes)
            where.append(f"LOWER(e.ext) IN ({placeholders})")
            params.extend(suffixes)

        for predicate, value in (
            ("e.size >= ?", min_size), ("e.size <= ?", max_size),
            ("e.mtime >= ?", modified_after), ("e.mtime < ?", modified_before),
        ):
            if value is not None:
                where.append(predicate)
                params.append(value)

        # Current filters narrow a saved collection, even when they conflict.
        note_states = {has_note, (rules or {}).get("has_note")} - {None}
        tag_states = {has_tags, (rules or {}).get("has_tags")} - {None}
        if len(note_states) > 1 or len(tag_states) > 1:
            return [], 0
        if note_states:
            where.append("length(trim(e.note, ?)) > 0" if True in note_states else "length(trim(e.note, ?)) = 0")
            params.append(" \t\r\n\u3000")
        if tag_states:
            tagged = "EXISTS (SELECT 1 FROM entry_tags et WHERE et.entry_id = e.id)"
            where.append(tagged if True in tag_states else "NOT " + tagged)

        if rules:
            cats = rules.get("categories") or []
            if cats:
                ph = ",".join("?" for _ in cats)
                where.append(f"e.category IN ({ph})")
                params.extend(cats)

            rule_exts = [
                (x.lower() if x.startswith(".") else f".{x.lower()}")
                for x in (rules.get("exts") or [])
                if x.strip()
            ]
            if rule_exts:
                ph = ",".join("?" for _ in rule_exts)
                where.append(f"LOWER(e.ext) IN ({ph})")
                params.extend(rule_exts)

            name_contains = (rules.get("name_contains") or "").strip()
            if name_contains:
                where.append("e.name LIKE ? ESCAPE '!'")
                params.append(literal_pattern(name_contains))

            path_contains = (rules.get("path_contains") or "").strip()
            if path_contains:
                where.append("REPLACE(e.path, char(92), '/') LIKE ? ESCAPE '!'")
                params.append(literal_pattern(path_contains.replace("\\", "/")))

            if rules.get("min_size") is not None:
                where.append("e.size >= ?")
                params.append(int(rules["min_size"]))

            if rules.get("max_size") is not None:
                where.append("e.size <= ?")
                params.append(int(rules["max_size"]))

            if rules.get("modified_within_days") is not None:
                cutoff = time.time() - int(rules["modified_within_days"]) * 86400
                where.append("e.mtime >= ?")
                params.append(cutoff)

            if rules.get("only_projects") is True:
                where.append("e.is_project = 1")
            elif rules.get("only_projects") is False:
                where.append("e.is_project = 0")

            if rules.get("only_starred") is True:
                where.append("e.starred = 1")

            tag_names = [t.strip() for t in (rules.get("tag_names") or []) if t.strip()]
            if tag_names:
                ph = ",".join("?" for _ in tag_names)
                where.append(
                    f"""EXISTS (
                        SELECT 1 FROM entry_tags et3
                        JOIN tags t3 ON t3.id = et3.tag_id
                        WHERE et3.entry_id = e.id AND t3.name IN ({ph})
                    )"""
                )
                params.extend(tag_names)

        sort_columns = {
            "mtime": "e.mtime",
            "size": "e.size",
            "name": "LOWER(e.name)",
            "category": "e.category",
        }
        col = sort_columns.get(sort_by, "e.mtime")
        direction = "ASC" if sort_dir.lower() == "asc" else "DESC"
        where_sql = " AND ".join(where)

        with self.connect() as conn:
            total_row = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM active_entries e JOIN mounts m ON m.id = e.mount_id WHERE {where_sql}",
                params,
            ).fetchone()
            total = int(total_row["cnt"]) if total_row else 0

            rows = conn.execute(
                f"""
                SELECT e.*, m.name AS mount_name, m.path AS mount_path
                FROM active_entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE {where_sql}
                ORDER BY {col} {direction}, e.id DESC
                LIMIT ? OFFSET ?
                """,
                params + [limit, offset],
            ).fetchall()
            items = self._attach_tags(conn, [dict(r) for r in rows])
            return items, total

    def update_full_hash(self, entry_id: int, full_hash: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE entries SET full_hash = ? WHERE id = ?", (full_hash, entry_id))

    # ---------- Tags ----------
    def list_tags(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT t.*, COUNT(e.id) AS count
                FROM tags t
                LEFT JOIN entry_tags et ON et.tag_id = t.id
                LEFT JOIN active_entries e ON e.id = et.entry_id
                GROUP BY t.id
                ORDER BY count DESC, t.name ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_tag(self, name: str, color: str = "#C85A32") -> dict[str, Any]:
        clean = name.strip()
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO tags (name, color, created_at) VALUES (?, ?, ?)",
                (clean, color, time.time()),
            )
            row = conn.execute(
                """
                SELECT t.*, COUNT(e.id) AS count
                FROM tags t
                LEFT JOIN entry_tags et ON et.tag_id = t.id
                LEFT JOIN active_entries e ON e.id = et.entry_id
                WHERE t.name = ?
                GROUP BY t.id
                """,
                (clean,),
            ).fetchone()
            return dict(row)

    def delete_tag(self, tag_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
            return cur.rowcount > 0

    def set_entry_tags(self, entry_id: int, tag_ids: list[int]) -> dict[str, Any] | None:
        unique_tids = list(dict.fromkeys(int(tid) for tid in tag_ids))
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM active_entries WHERE id = ?", (entry_id,)).fetchone():
                return None
            valid_tids: set[int] = set()
            if unique_tids:
                for i in range(0, len(unique_tids), 500):
                    chunk = unique_tids[i : i + 500]
                    ph = ",".join("?" for _ in chunk)
                    rows = conn.execute(
                        f"SELECT id FROM tags WHERE id IN ({ph})", chunk
                    ).fetchall()
                    valid_tids.update(int(r["id"]) for r in rows)
                if not valid_tids:
                    raise ValueError("指定的标签不存在或已被删除")
            existing = {
                int(r["tag_id"])
                for r in conn.execute(
                    "SELECT tag_id FROM entry_tags WHERE entry_id = ?", (entry_id,)
                ).fetchall()
            }
            to_remove = existing - valid_tids
            to_add = valid_tids - existing
            if to_remove:
                conn.executemany(
                    "DELETE FROM entry_tags WHERE entry_id = ? AND tag_id = ?",
                    [(entry_id, tid) for tid in to_remove],
                )
            if to_add:
                conn.executemany(
                    "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'manual')",
                    [(entry_id, tid) for tid in to_add],
                )
        return self.get_entry(entry_id)

    @staticmethod
    def _apply_auto_tags(
        conn: sqlite3.Connection, mount_id: int, queue: list[tuple[str, list[tuple[str, str]]]]
    ) -> None:
        """One transaction for the scan, rather than reconnecting for each tagged file."""
        now = time.time()
        tags = {name: color for _, specs in queue for name, color in specs}
        conn.executemany(
            "INSERT OR IGNORE INTO tags (name, color, created_at) VALUES (?, ?, ?)",
            ((name, color, now) for name, color in tags.items()),
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source)
            SELECT e.id, t.id, 'auto' FROM active_entries e JOIN tags t ON t.name = ?
            WHERE e.path = ? AND e.mount_id = ?
            """,
            ((name, path, mount_id) for path, specs in queue for name, _ in specs),
        )

    # ---------- Smart Collections ----------
    def list_collections(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM smart_collections ORDER BY id ASC"
            ).fetchall()
        collections = []
        for r in rows:
            d = dict(r)
            d["rules"] = json.loads(d.pop("rules_json") or "{}")
            _, cnt = self.query_entries(rules=d["rules"], limit=1, offset=0)
            d["count"] = cnt
            collections.append(d)
        return collections

    def get_collection(self, collection_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            r = conn.execute(
                "SELECT * FROM smart_collections WHERE id = ?", (collection_id,)
            ).fetchone()
            if not r:
                return None
            d = dict(r)
            d["rules"] = json.loads(d.pop("rules_json") or "{}")
            return d

    def create_collection(
        self, name: str, icon: str, description: str, rules: dict[str, Any]
    ) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO smart_collections (name, icon, description, rules_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name.strip(), icon, description.strip(), json.dumps(rules, ensure_ascii=False), time.time()),
            )
            cid = cur.lastrowid
        assert cid is not None
        self.log_activity("collection_created", f"新建智能合集「{name.strip()}」")
        col = self.get_collection(int(cid))
        assert col is not None
        _, cnt = self.query_entries(rules=col["rules"], limit=1, offset=0)
        col["count"] = cnt
        return col

    def update_collection(
        self, collection_id: int, fields: dict[str, Any]
    ) -> dict[str, Any] | None:
        updates: dict[str, Any] = {}
        if "name" in fields and fields["name"] is not None:
            updates["name"] = str(fields["name"]).strip()
        if "icon" in fields and fields["icon"] is not None:
            updates["icon"] = str(fields["icon"])
        if "description" in fields and fields["description"] is not None:
            updates["description"] = str(fields["description"]).strip()
        if "rules" in fields and fields["rules"] is not None:
            updates["rules_json"] = json.dumps(fields["rules"], ensure_ascii=False)
        if updates:
            sets = ", ".join(f"{k} = ?" for k in updates)
            with self.connect() as conn:
                conn.execute(
                    f"UPDATE smart_collections SET {sets} WHERE id = ?",
                    list(updates.values()) + [collection_id],
                )
        col = self.get_collection(collection_id)
        if col:
            _, cnt = self.query_entries(rules=col["rules"], limit=1, offset=0)
            col["count"] = cnt
        return col

    def delete_collection(self, collection_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM smart_collections WHERE id = ?", (collection_id,))
            return cur.rowcount > 0

    # ---------- Stats & Health ----------
    def get_overview_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            totals = conn.execute(
                """
                SELECT
                    COUNT(*) AS total_entries,
                    SUM(CASE WHEN e.is_project = 1 THEN 1 ELSE 0 END) AS total_projects,
                    SUM(CASE WHEN e.is_project = 0 THEN 1 ELSE 0 END) AS total_files,
                    COALESCE(SUM(e.size), 0) AS total_size,
                    SUM(CASE WHEN e.starred = 1 THEN 1 ELSE 0 END) AS starred_count
                FROM active_entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1
                """
            ).fetchone()
            cat_rows = conn.execute(
                """
                SELECT e.category, COUNT(*) AS count, COALESCE(SUM(e.size), 0) AS size
                FROM active_entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1
                GROUP BY e.category
                ORDER BY count DESC
                """
            ).fetchall()
            return {
                "total_entries": int(totals["total_entries"] or 0),
                "total_projects": int(totals["total_projects"] or 0),
                "total_files": int(totals["total_files"] or 0),
                "total_size": int(totals["total_size"] or 0),
                "starred_count": int(totals["starred_count"] or 0),
                "categories": [dict(r) for r in cat_rows],
            }

    def get_duplicate_candidates(self, *, limit: int = 100) -> list[list[dict[str, Any]]]:
        """Group non-empty files by size and fingerprint; -1 requests all groups."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                WITH candidates AS (
                    SELECT e.quick_hash, e.size
                    FROM active_entries e JOIN mounts m ON m.id = e.mount_id
                    WHERE m.enabled = 1 AND e.is_project = 0 AND e.size > 0 AND e.quick_hash != ''
                    GROUP BY e.size, e.quick_hash
                    HAVING COUNT(*) > 1
                    ORDER BY e.size DESC, e.quick_hash
                    LIMIT ?
                )
                SELECT e.*, m.name AS mount_name, m.path AS mount_path
                FROM candidates c
                JOIN active_entries e ON e.quick_hash = c.quick_hash AND e.size = c.size
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1 AND e.is_project = 0
                ORDER BY e.size DESC, e.quick_hash, e.mtime, e.id
                """,
                (limit,),
            ).fetchall()
            groups: dict[tuple[int, str], list[dict[str, Any]]] = {}
            for start in range(0, len(rows), 500):
                batch = [dict(row) for row in rows[start : start + 500]]
                for item in self._attach_tags(conn, batch):
                    groups.setdefault((item["size"], item["quick_hash"]), []).append(item)
            return list(groups.values())

    def count_unfingerprinted_files(self) -> int:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) FROM active_entries e JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1 AND e.is_project = 0 AND e.size > 0 AND e.quick_hash = ''
                """
            ).fetchone()
            return int(row[0])

    def get_largest_entries(self, limit: int = 20, include_projects: bool = False) -> list[dict[str, Any]]:
        proj_filter = "" if include_projects else "AND e.is_project = 0"
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT e.*, m.name AS mount_name, m.path AS mount_path
                FROM active_entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1 {proj_filter}
                ORDER BY e.size DESC, e.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return self._attach_tags(conn, [dict(r) for r in rows])
