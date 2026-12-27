from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Iterator
from weakref import WeakValueDictionary

from .batch_undo import BatchField, BatchUndo, UNDO_SECONDS, snapshot
from .ai.schema import SCHEMA as AI_SCHEMA
from . import auto_tag_rules, content_search, han_search
from .config import DB_PATH, DEFAULT_SMART_COLLECTIONS
from .folder_browser import folder_predicates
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

CREATE TABLE IF NOT EXISTS auto_tag_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE RESTRICT,
    rules_json TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_run_at REAL,
    last_matched INTEGER,
    last_added INTEGER,
    last_mount_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_auto_tag_rules_tag ON auto_tag_rules(tag_id);

CREATE TABLE IF NOT EXISTS auto_tag_routes (
    original TEXT PRIMARY KEY,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE
);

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

CREATE TABLE IF NOT EXISTS agent_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    agent_name TEXT NOT NULL DEFAULT 'AI Agent',
    status TEXT NOT NULL DEFAULT 'pending',
    actions_json TEXT NOT NULL DEFAULT '[]',
    applied_result_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL,
    decided_at REAL
);

CREATE INDEX IF NOT EXISTS idx_agent_proposals_status ON agent_proposals(status, created_at DESC);

CREATE TABLE IF NOT EXISTS agent_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_name TEXT NOT NULL DEFAULT 'MCP Agent',
    tool_name TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'L1',
    summary TEXT NOT NULL,
    affected_count INTEGER NOT NULL DEFAULT 0,
    detail_json TEXT NOT NULL DEFAULT '{}',
    undo_token TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_audit_created ON agent_audit_logs(created_at DESC);

CREATE TABLE IF NOT EXISTS agent_idempotency (
    request_id TEXT PRIMARY KEY,
    tool_name TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_agent_idem_created ON agent_idempotency(created_at DESC);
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


@dataclass
class EntryQuery:
    source: str
    where: list[str]
    params: list[Any]
    scope: str | None
    words: list[str]
    frequent_han: tuple[int, int, str, list[str]] | None

    @property
    def from_sql(self) -> str:
        return f"FROM {self.source} JOIN mounts m ON m.id = e.mount_id WHERE {' AND '.join(self.where)}"


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._batch_undo: BatchUndo | None = None
        self._scan_locks: WeakValueDictionary[int, threading.RLock] = WeakValueDictionary()
        self._fts5_enabled = False
        self._han_enabled = False
        self.init_db()

    def scan_lock(self, mount_id: int) -> threading.RLock:
        """Serialize watcher, HTTP and mount settings changes without locking other mounts."""
        with self._lock:
            return self._scan_locks.setdefault(mount_id, threading.RLock())

    @contextmanager
    def read_snapshot(self) -> Iterator[sqlite3.Connection]:
        """WAL readers see one committed revision, even during a long scan transaction."""
        conn = sqlite3.connect(str(self.db_path), timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            yield conn
        finally:
            conn.close()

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
                if self._han_enabled and conn.in_transaction and conn.total_changes:
                    han_search.flush(conn)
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
            if self._fts5_enabled:
                han_search.initialize(conn)
                self._han_enabled = True
            conn.execute("CREATE INDEX IF NOT EXISTS idx_active_name ON entries(missing_since, name COLLATE NOCASE, id)")
            # Clean any previously indexed local runtime token files (defense-in-depth for H2).
            runtime_exact = str((self.db_path.parent / "runtime.json").resolve())
            runtime_prefix = runtime_exact + "."
            conn.execute(
                "DELETE FROM entries WHERE path = ? OR path LIKE ? ESCAPE '!'",
                (runtime_exact, runtime_prefix.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"),
            )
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

            conn.commit()
            conn.executescript(AI_SCHEMA)
            content_search.initialize(conn, self._fts5_enabled)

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
                    "SELECT id, path, file_key, quick_hash, missing_since, note, size, mtime, ctime, "
                    "is_project, project_type, project_file_count, category FROM entries WHERE mount_id = ?",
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
                    current = existing[rec["path"]]
                    if current["missing_since"] is None and all(
                        current[k] == rec.get(k, "") for k in (
                            "file_key", "quick_hash", "size", "mtime", "ctime", "is_project",
                            "project_type", "project_file_count", "category",
                        )
                    ):
                        continue  # Avoid re-tokenizing unchanged entries through all FTS triggers.
                    note_val = str(current["note"] or "")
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
                        SELECT 1 FROM entry_tags WHERE entry_id = entries.id AND source <> 'auto'
                    )
                    """, (mount_id, now - 30 * 86400),
                )
            if auto_tags:
                self._apply_auto_tags(conn, mount_id, auto_tags)
            auto_tag_rules.apply_scan(self, conn, mount_id, seen_paths if error_count else None)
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
            summaries = conn.execute(
                f"SELECT entry_id, summary FROM ai_current WHERE entry_id IN ({placeholders})", chunk
            )
            by_id = {row["entry_id"]: row["summary"] for row in summaries}
            for item in entries[i:i + chunk_size]:
                item["ai_summary"] = by_id.get(item["id"], "")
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
        self, ids: list[int] | Callable[[sqlite3.Connection], list[int]],
        field: BatchField, receipt: dict[str, Any] | None
    ) -> Iterator[sqlite3.Connection]:
        # Publish the receipt only after commit, still under the writer lock.
        with self._lock:
            with self.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                # Resolve dynamic scopes inside the same write transaction as their undo snapshot.
                dynamic = callable(ids)
                selected = ids(conn) if dynamic else ids
                before = snapshot(conn, selected, field) if receipt is not None else {}
                if field == "annotations":
                    last_tag = conn.execute("SELECT COALESCE(MAX(id), 0) FROM tags").fetchone()[0]
                yield conn
                undo = BatchUndo.capture(conn, field, before) if before else None
                if field == "annotations" and undo:
                    undo.created_tags = tuple(tuple(row) for row in conn.execute(
                        "SELECT id,name,color FROM tags WHERE id>?", (last_tag,)))
            if dynamic and not selected and receipt is not None:
                receipt.update(changed=0, undo_token=None, undo_seconds=0)
                return  # A no-op rule run must not invalidate the last useful undo.
            self._batch_undo = undo if undo and undo.changes else None
            if receipt is not None:
                receipt.update(
                    changed=len(undo.changes) if undo else 0,
                    undo_token=self._batch_undo.token if self._batch_undo else None,
                    undo_seconds=UNDO_SECONDS,
                )

    def active_undo_token(self) -> str | None:
        with self._lock:
            undo = self._batch_undo
            if undo and time.monotonic() >= undo.expires:
                self._batch_undo = undo = None
            return undo.token if undo else None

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
                    f"""
                    UPDATE entries SET starred = ?
                    WHERE id IN ({ph})
                      AND missing_since IS NULL
                      AND mount_id IN (SELECT id FROM mounts WHERE enabled = 1)
                    """,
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
                    f"""
                    SELECT e.id FROM active_entries e
                    JOIN mounts m ON m.id = e.mount_id
                    WHERE m.enabled = 1 AND e.id IN ({ph})
                    """,
                    chunk,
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

    @staticmethod
    def _next_note(existing: str, text: str, mode: str) -> str:
        if mode == "replace":
            return text
        if not text or text in existing:
            return existing
        return existing + ("\n" if existing and not existing.endswith("\n") else "") + text

    @classmethod
    def note_plan(cls, conn, ids, note, mode):
        # Bind the preview to the exact files, operation and notes, including unseen pages.
        digest = hashlib.sha256(json.dumps([mode, note]).encode())
        changed, existing, total, examples = 0, 0, 0, []
        for row in conn.execute(
            "SELECT e.* FROM active_entries e JOIN mounts m ON m.id=e.mount_id "
            "WHERE m.enabled=1 AND e.id IN (SELECT value FROM json_each(?)) ORDER BY e.id",
            (json.dumps(ids),),
        ):
            total += 1
            old = row["note"] or ""
            new = cls._next_note(old, note.strip(), mode)
            digest.update(json.dumps([row["id"], cls._entry_identity(row), old]).encode())
            if old != new:
                changed += 1
                existing += bool(old.strip())
                if len(examples) < 4:
                    examples.append({"name": row["name"], "before": old, "after": new})
        return {"total": total, "changed": changed, "existing": existing,
                "examples": examples, "revision": digest.hexdigest()}

    def batch_update_notes(
        self,
        entry_ids: list[int],
        note: str,
        mode: str = "replace",
        *,
        receipt: dict[str, Any] | None = None,
        revision: str | None = None,
    ) -> int:
        unique_eids = list(dict.fromkeys(int(i) for i in entry_ids))
        if not unique_eids:
            return 0
        if mode not in ("replace", "append"):
            raise ValueError(f"Unsupported batch note mode: {mode}")

        updated = 0
        clean_note = note.strip()
        with self._batch_write(unique_eids, "note", receipt) as conn:
            if revision and self.note_plan(conn, unique_eids, note, mode)["revision"] != revision:
                raise ValueError("选中档案或备注已变化，请重新预览")
            for i in range(0, len(unique_eids), 500):
                chunk = unique_eids[i : i + 500]
                ph = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"""
                    SELECT e.id, e.name, e.rel_path, e.note FROM active_entries e
                    JOIN mounts m ON m.id = e.mount_id
                    WHERE m.enabled = 1 AND e.id IN ({ph})
                    """,
                    chunk,
                ).fetchall()
                updates: list[tuple[str, str, str, int]] = []
                for r in rows:
                    new_note = self._next_note(r["note"] or "", clean_note, mode)
                    py_full, py_abbr = build_search_pinyin(r["name"], r["rel_path"], new_note)
                    updates.append((new_note, py_full, py_abbr, int(r["id"])))
                if updates:
                    conn.executemany(
                        "UPDATE entries SET note = ?, pinyin_full = ?, pinyin_abbr = ? WHERE id = ?",
                        updates,
                    )
                    updated += len(updates)
        mode_label = "批量写入备注" if mode == "replace" else "批量追加备注"
        self.log_activity("batch_notes", f"{mode_label}：影响 {updated} 项条目")
        return updated

    def get_entry(self, entry_id: int, *, enabled_only: bool = False) -> dict[str, Any] | None:
        enabled_clause = "AND m.enabled = 1" if enabled_only else ""
        with self.connect() as conn:
            row = conn.execute(
                f"""
                SELECT e.*, m.name AS mount_name, m.path AS mount_path
                FROM active_entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE e.id = ? {enabled_clause}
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

    def entry_query(
        self,
        conn: sqlite3.Connection,
        *,
        q: str = "",
        category: str | None = None,
        mount_id: int | None = None,
        folder: str = "",
        folder_recursive: bool = True,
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
        selected_ids: list[int] | None = None,
    ) -> EntryQuery:
        """Build the same unpaged filter for listings, exports and folder summaries."""
        where: list[str] = ["m.enabled = 1"]
        indexed_terms = False
        frequent_han = None
        params: list[Any] = []

        def literal_pattern(value: str) -> str:
            # Keep LIKE's ASCII case folding, but search user input literally.
            return "%" + value.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"

        scope, words = content_search.parse(q.strip())
        if scope:
            clause, values = content_search.predicate(scope, words, self._fts5_enabled)
            where.append(clause)
            params.extend(values)
            indexed_terms = True
        elif q.strip():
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
                where[-1] = f"({where[-1]} OR e.id IN (SELECT entry_id FROM ai_current WHERE summary LIKE ? ESCAPE '!'))"
                params.extend([like, literal_pattern(path), like, like, like])
            else:
                tokens = list(dict.fromkeys(normalize_query_tokens(term)))
                if len(tokens) > 64:
                    raise ValueError("搜索关键词过多，请减少到 64 个以内")
                tag_py_cache = []
                if any(t.isascii() and t.isalnum() for t in tokens):
                    tag_py_cache = [
                        (int(r["id"]), to_pinyin_full(r["name"]), to_pinyin_abbr(r["name"]))
                        for r in conn.execute("SELECT id, name FROM tags")
                    ]
                for tok in tokens:
                    like = literal_pattern(tok)
                    pinyin = tok.isascii() and tok.isalnum()
                    tag_ids = [tid for tid, full, abbr in tag_py_cache if tok in full or tok in abbr] if pinyin else []
                    tag_clause = "name LIKE ? ESCAPE '!'"
                    if tag_ids:
                        tag_clause += " OR id IN (SELECT value FROM json_each(?))"
                    # Resolve secondary matches once per term instead of probing tags for every entry.
                    secondary = (
                        "SELECT entry_id FROM entry_tags WHERE tag_id IN "
                        f"(SELECT id FROM tags WHERE {tag_clause}) "
                        "UNION ALL SELECT entry_id FROM ai_current WHERE summary LIKE ? ESCAPE '!'"
                    )
                    if self._fts5_enabled and len(tok) >= 3 and "\x00" not in tok:
                        indexed_terms = True
                        match = _fts5_phrase(tok)
                        if not pinyin:
                            match = "{name rel_path note} : " + match
                        where.append("e.id IN (SELECT rowid FROM entries_fts WHERE entries_fts MATCH ? "
                                     f"UNION ALL {secondary})")
                        params.append(match)
                    elif self._han_enabled and han_search.PAIR.fullmatch(tok):
                        indexed_terms = True
                        where.append(f"e.id IN ({han_search.MATCH} UNION ALL {secondary})")
                        params.extend([tok] * 4)
                    else:
                        columns = ["name", "rel_path", "note"]
                        if pinyin:
                            columns.extend(["pinyin_full", "pinyin_abbr"])
                        plain = " OR ".join(f"e.{col} LIKE ? ESCAPE '!'" for col in columns)
                        where.append(f"({plain} OR e.id IN ({secondary}))")
                        params.extend([like] * len(columns))
                    params.append(like)
                    if tag_ids:
                        params.append(json.dumps(tag_ids))
                    params.append(like)
                    if indexed_terms and len(tokens) == 1 and re.fullmatch(r"[一-鿿]+", tok):
                        # A common literal Han term can be checked directly while walking
                        # the ordered page. Keep identical tag/summary and scope filters.
                        frequent_han = (
                            len(where) - 1, len(params),
                            "(instr(e.name, ?) OR instr(e.rel_path, ?) OR instr(e.note, ?) "
                            f"OR e.id IN ({secondary}))", [tok, tok, tok, like, like],
                        )

        if category:
            where.append("e.category = ?")
            params.append(category)

        if mount_id is not None:
            where.append("e.mount_id = ?")
            params.append(mount_id)
            for predicate, value in folder_predicates(folder, folder_recursive):
                where.append(predicate)
                params.append(value)
        elif folder or not folder_recursive:
            raise ValueError("子目录筛选需要指定挂载目录")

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
            where.append("0")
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

        if selected_ids is not None:
            where.append("e.id IN (SELECT value FROM json_each(?))")
            params.append(json.dumps(selected_ids))
        # SQLite can otherwise walk the whole mtime index even for one FTS hit.
        source = "active_entries e"
        if indexed_terms:
            source = "entries e NOT INDEXED"
            where.append("e.missing_since IS NULL")
        return EntryQuery(source, where, params, scope, words, frequent_han)

    def query_entries(
        self,
        *,
        sort_by: str = "mtime",
        sort_dir: str = "desc",
        limit: int = 120,
        offset: int = 0,
        selection_only: bool = False,
        with_hits: bool = False,
        inventory=None,
        **filters: Any,
    ) -> tuple[list[dict[str, Any]], int]:
        sort_columns = {
            "mtime": "e.mtime",
            "size": "e.size",
            "name": "e.name COLLATE NOCASE",
            "category": "e.category",
        }
        col = sort_columns.get(sort_by, "e.mtime")
        direction = "ASC" if sort_dir.lower() == "asc" else "DESC"

        with self.read_snapshot() as conn:
            query = self.entry_query(conn, **filters)
            total_row = conn.execute(
                f"SELECT COUNT(*) AS cnt {query.from_sql}", query.params,
            ).fetchone()
            total = int(total_row["cnt"]) if total_row else 0
            if limit == 0 or offset >= total:
                return [], total
            # Common searches benefit from the ordered indexes and early LIMIT.
            if total > 2000 and 0 < limit <= 500:
                query.source = "active_entries e"
                if query.frequent_han and col == "e.mtime" and offset + limit <= 1000:
                    position, used, clause, values = query.frequent_han
                    query.where[position] = clause
                    query.params = values + query.params[used:]

            columns = ("e.id,e.name,e.path,e.starred,trim(e.note)<>'' AS has_note" if selection_only
                       else "e.*, m.name AS mount_name, m.path AS mount_path")
            if inventory is not None and total != inventory.options.expected:
                return [], total
            cursor = conn.execute(
                f"""
                SELECT {columns}
                {query.from_sql}
                ORDER BY {col} {direction}, e.id DESC
                LIMIT ? OFFSET ?
                """,
                query.params + [limit, offset],
            )
            if inventory is not None:
                while batch := cursor.fetchmany(250):
                    inventory.write(self._attach_tags(conn, [dict(r) for r in batch]))
                return [], total
            rows = cursor.fetchall()
            if selection_only:
                return [dict(r) for r in rows], total
            items = self._attach_tags(conn, [dict(r) for r in rows])
            if with_hits:
                content_search.attach_hits(conn, items, query.scope, query.words)
            return items, total

    def update_full_hash(self, entry_id: int, full_hash: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE entries SET full_hash = ? WHERE id = ?", (full_hash, entry_id))

    # ---------- Tags ----------
    def list_tags(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT t.*, COUNT(e.id) AS count,
                    (SELECT COUNT(*) FROM auto_tag_rules r WHERE r.tag_id=t.id) AS auto_rule_count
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
                SELECT t.*, COUNT(e.id) AS count,
                    (SELECT COUNT(*) FROM auto_tag_rules r WHERE r.tag_id=t.id) AS auto_rule_count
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
            cur = conn.execute(
                "DELETE FROM tags WHERE id=? AND NOT EXISTS (SELECT 1 FROM auto_tag_rules WHERE tag_id=tags.id)",
                (tag_id,),
            )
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
        routes = dict(conn.execute(
            "SELECT original,t.name FROM auto_tag_routes r JOIN tags t ON t.id=r.tag_id"))
        if routes:
            queue = [(path, [(routes.get(n,n),color) for n,color in specs]) for path,specs in queue]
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
            _, cnt = self.query_entries(rules=d["rules"], limit=0, offset=0)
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
        _, cnt = self.query_entries(rules=col["rules"], limit=0, offset=0)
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
            _, cnt = self.query_entries(rules=col["rules"], limit=0, offset=0)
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

    # ---------- Agent Audit Logs ----------
    def record_agent_audit(
        self,
        *,
        tool_name: str,
        level: str,
        summary: str,
        affected_count: int = 0,
        detail: dict[str, Any] | None = None,
        undo_token: str = "",
        agent_name: str = "MCP Agent",
    ) -> dict[str, Any]:
        now = time.time()
        detail_payload = detail or {}
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO agent_audit_logs
                    (agent_name, tool_name, level, summary, affected_count, detail_json, undo_token, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    agent_name.strip() or "MCP Agent",
                    tool_name.strip(),
                    level,
                    summary.strip(),
                    int(affected_count),
                    json.dumps(detail_payload, ensure_ascii=False),
                    undo_token or "",
                    now,
                ),
            )
            log_id = int(cur.lastrowid or 0)
            conn.execute(
                """
                DELETE FROM agent_audit_logs
                WHERE id NOT IN (
                    SELECT id FROM agent_audit_logs ORDER BY id DESC LIMIT 500
                )
                """
            )
        return {
            "id": log_id,
            "agent_name": agent_name.strip() or "MCP Agent",
            "tool_name": tool_name.strip(),
            "level": level,
            "summary": summary.strip(),
            "affected_count": int(affected_count),
            "detail": detail_payload,
            "undo_token": undo_token or "",
            "created_at": now,
        }

    def list_agent_audit_logs(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM agent_audit_logs ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            raw_detail = d.pop("detail_json", "{}")
            try:
                d["detail"] = json.loads(raw_detail) if raw_detail else {}
            except json.JSONDecodeError:
                d["detail"] = {}
            result.append(d)
        return result

    def count_agent_audit_logs(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) FROM agent_audit_logs").fetchone()
            return int(row[0]) if row else 0

    # ---------- Agent L3 Proposals ----------
    @staticmethod
    def _serialize_proposal(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        try:
            actions = json.loads(d.pop("actions_json", "[]") or "[]")
        except json.JSONDecodeError:
            actions = []
        try:
            applied_raw = json.loads(d.pop("applied_result_json", "{}") or "{}")
        except json.JSONDecodeError:
            applied_raw = {}
        public_applied = {k: v for k, v in applied_raw.items() if not k.startswith("_")}
        d["actions"] = actions
        d["applied_result"] = public_applied
        return d

    # ---------- Agent Idempotency ----------
    def get_idempotent_result(self, request_id: str, tool_name: str) -> dict[str, Any] | None:
        clean = request_id.strip()
        if not clean:
            return None
        with self.connect() as conn:
            row = conn.execute(
                "SELECT tool_name, response_json FROM agent_idempotency WHERE request_id = ?",
                (clean,),
            ).fetchone()
        if not row or row["tool_name"] != tool_name:
            return None
        try:
            return json.loads(row["response_json"])
        except json.JSONDecodeError:
            return None

    def save_idempotent_result(self, request_id: str, tool_name: str, result: dict[str, Any]) -> None:
        clean = request_id.strip()
        if not clean:
            return
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO agent_idempotency (request_id, tool_name, response_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (clean, tool_name, json.dumps(result, ensure_ascii=False), time.time()),
            )
            conn.execute(
                """
                DELETE FROM agent_idempotency
                WHERE request_id NOT IN (
                    SELECT request_id FROM agent_idempotency ORDER BY created_at DESC LIMIT 1000
                )
                """
            )

    @staticmethod
    def _entry_identity(row: sqlite3.Row) -> list[Any]:
        return [
            str(row["file_key"] or ""),
            int(row["size"] or 0),
            float(row["mtime"] or 0.0),
            str(row["quick_hash"] or ""),
        ]

    @staticmethod
    def _normalize_tag_pairs(pairs: list[list[Any]]) -> list[list[Any]]:
        return sorted([[int(tid), str(src)] for tid, src in pairs], key=lambda x: (x[0], x[1]))

    def create_agent_proposal(
        self,
        *,
        title: str,
        summary: str = "",
        agent_name: str = "AI Agent",
        actions: list[dict[str, Any]],
    ) -> dict[str, Any]:
        now = time.time()
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("提案标题不能为空")
        if not actions:
            raise ValueError("提案至少需要包含一条零侵入整理动作")

        referenced_eids: set[int] = set()
        for act in actions:
            for eid in act.get("entry_ids") or []:
                referenced_eids.add(int(eid))

        with self.connect() as conn:
            expected_identities: dict[str, list[Any]] = {}
            if referenced_eids:
                eid_list = sorted(referenced_eids)
                for i in range(0, len(eid_list), 500):
                    chunk = eid_list[i : i + 500]
                    ph = ",".join("?" for _ in chunk)
                    erows = conn.execute(
                        f"""
                        SELECT e.id, e.file_key, e.size, e.mtime, e.quick_hash
                        FROM active_entries e
                        JOIN mounts m ON m.id = e.mount_id
                        WHERE m.enabled = 1 AND e.id IN ({ph})
                        """,
                        chunk,
                    ).fetchall()
                    for er in erows:
                        expected_identities[str(er["id"])] = self._entry_identity(er)

            initial_meta = {"_expected_identities": expected_identities} if expected_identities else {}
            cur = conn.execute(
                """
                INSERT INTO agent_proposals
                    (title, summary, agent_name, status, actions_json, applied_result_json, created_at)
                VALUES (?, ?, ?, 'pending', ?, ?, ?)
                """,
                (
                    clean_title,
                    summary.strip(),
                    agent_name.strip() or "AI Agent",
                    json.dumps(actions, ensure_ascii=False),
                    json.dumps(initial_meta, ensure_ascii=False),
                    now,
                ),
            )
            pid = int(cur.lastrowid or 0)
            row = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (pid,)).fetchone()
        assert row is not None
        self.log_activity("agent_proposal_created", f"收到 Agent 整理提案「{clean_title}」")
        return self._serialize_proposal(row)

    def get_agent_proposal(self, proposal_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
        return self._serialize_proposal(row) if row else None

    def list_agent_proposals(self, status: str = "all", limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self.connect() as conn:
            if status in ("pending", "applied", "rejected", "reverted"):
                rows = conn.execute(
                    "SELECT * FROM agent_proposals WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, safe_limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM agent_proposals ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, id DESC LIMIT ?",
                    (safe_limit,),
                ).fetchall()
        return [self._serialize_proposal(r) for r in rows]

    def count_pending_proposals(self) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM agent_proposals WHERE status = 'pending'"
            ).fetchone()
            return int(row[0]) if row else 0

    def reject_agent_proposal(self, proposal_id: int, reason: str = "") -> dict[str, Any] | None:
        now = time.time()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
            if not row:
                return None
            if row["status"] != "pending":
                raise ValueError(f"仅待审批提案可驳回（当前状态：{row['status']}）")
            result_payload = {"rejected_reason": reason.strip()} if reason.strip() else {}
            conn.execute(
                """
                UPDATE agent_proposals
                SET status = 'rejected', applied_result_json = ?, decided_at = ?
                WHERE id = ?
                """,
                (json.dumps(result_payload, ensure_ascii=False), now, proposal_id),
            )
            updated = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
        assert updated is not None
        self.log_activity("agent_proposal_rejected", f"驳回 Agent 提案「{updated['title']}」")
        return self._serialize_proposal(updated)

    def apply_agent_proposal(self, proposal_id: int) -> tuple[dict[str, Any], dict[str, Any]]:
        """Atomically apply zero-intrusion actions with file-identity guard and per-field revert snapshot."""
        now = time.time()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
            if not row:
                raise LookupError("提案不存在")
            if row["status"] != "pending":
                raise ValueError(f"仅待审批提案可执行（当前状态：{row['status']}）")
            actions = json.loads(row["actions_json"] or "[]")
            initial_stored = json.loads(row["applied_result_json"] or "{}")
            expected_identities: dict[str, list[Any]] = initial_stored.get("_expected_identities") or {}

            referenced_eids: set[int] = set()
            for act in actions:
                for eid in act.get("entry_ids") or []:
                    referenced_eids.add(int(eid))

            def _capture_entries(target_ids: list[int]) -> dict[str, dict[str, Any]]:
                out: dict[str, dict[str, Any]] = {}
                for i in range(0, len(target_ids), 500):
                    chunk = target_ids[i : i + 500]
                    ph = ",".join("?" for _ in chunk)
                    erows = conn.execute(
                        f"""
                        SELECT e.id, e.file_key, e.size, e.mtime, e.quick_hash, e.starred, e.note
                        FROM active_entries e
                        JOIN mounts m ON m.id = e.mount_id
                        WHERE m.enabled = 1 AND e.id IN ({ph})
                        """,
                        chunk,
                    ).fetchall()
                    for er in erows:
                        out[str(er["id"])] = {
                            "identity": self._entry_identity(er),
                            "starred": int(er["starred"]),
                            "note": er["note"] or "",
                            "tags": [],
                        }
                    trows = conn.execute(
                        f"SELECT entry_id, tag_id, source FROM entry_tags WHERE entry_id IN ({ph})",
                        chunk,
                    ).fetchall()
                    for tr in trows:
                        snap = out.get(str(tr["entry_id"]))
                        if snap is not None:
                            snap["tags"].append([int(tr["tag_id"]), str(tr["source"])])
                for snap in out.values():
                    snap["tags"] = self._normalize_tag_pairs(snap["tags"])
                return out

            before_all = _capture_entries(sorted(referenced_eids)) if referenced_eids else {}
            # Filter out entries whose underlying file changed since proposal submission (H3) or disabled mount (M1).
            valid_snapshots: dict[str, dict[str, Any]] = {}
            skipped_entries = 0
            for eid in referenced_eids:
                key = str(eid)
                cur = before_all.get(key)
                if cur is None:
                    skipped_entries += 1
                    continue
                exp_id = expected_identities.get(key)
                if exp_id is not None and cur["identity"] != exp_id:
                    skipped_entries += 1
                    continue
                valid_snapshots[key] = cur

            created_tags: list[str] = []
            created_tag_ids: list[int] = []
            created_collections: list[str] = []
            created_collection_ids: list[int] = []
            previous_collections_by_id: dict[int, dict[str, Any]] = {}
            touched_fields_by_eid: dict[int, set[str]] = {}
            affected_entry_ids: set[int] = set()
            applied_actions = 0

            def _ensure_tag(tag_name: str, color: str = "#C85A32", create: bool = True) -> int | None:
                clean = tag_name.strip()
                existing_tag = conn.execute(
                    "SELECT id FROM tags WHERE name = ?", (clean,)
                ).fetchone()
                if existing_tag:
                    return int(existing_tag["id"])
                if not create:
                    return None
                cur = conn.execute(
                    "INSERT INTO tags (name, color, created_at) VALUES (?, ?, ?)",
                    (clean, color, now),
                )
                tid = int(cur.lastrowid or 0)
                created_tags.append(clean)
                created_tag_ids.append(tid)
                return tid

            for act in actions:
                act_type = act.get("type")
                if act_type == "tag":
                    eids = [int(x) for x in (act.get("entry_ids") or []) if str(int(x)) in valid_snapshots]
                    tag_names = [str(n).strip() for n in (act.get("tag_names") or []) if str(n).strip()]
                    mode = act.get("mode") or "add"
                    if not eids or not tag_names:
                        continue
                    create_missing = mode != "remove"
                    tids = [
                        tid
                        for n in tag_names
                        if (tid := _ensure_tag(n, create=create_missing)) is not None
                    ]
                    if not tids:
                        continue
                    if mode == "replace":
                        t_ph = ",".join("?" for _ in tids)
                        for i in range(0, len(eids), 400):
                            chunk = eids[i : i + 400]
                            e_ph = ",".join("?" for _ in chunk)
                            conn.execute(
                                f"DELETE FROM entry_tags WHERE entry_id IN ({e_ph}) AND tag_id NOT IN ({t_ph})",
                                [*chunk, *tids],
                            )
                        conn.executemany(
                            "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'agent')",
                            ((eid, tid) for eid in eids for tid in tids),
                        )
                    elif mode == "remove":
                        conn.executemany(
                            "DELETE FROM entry_tags WHERE entry_id = ? AND tag_id = ?",
                            ((eid, tid) for eid in eids for tid in tids),
                        )
                    else:
                        conn.executemany(
                            "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'agent')",
                            ((eid, tid) for eid in eids for tid in tids),
                        )
                    for eid in eids:
                        touched_fields_by_eid.setdefault(eid, set()).add("tags")
                    affected_entry_ids.update(eids)
                    applied_actions += 1

                elif act_type == "review_duplicates":
                    eids = [int(x) for x in (act.get("entry_ids") or []) if str(int(x)) in valid_snapshots]
                    tag_name = str(act.get("tag_name") or "待复核副本").strip() or "待复核副本"
                    if not eids:
                        continue
                    tid = _ensure_tag(tag_name, color="#D97706", create=True)
                    assert tid is not None
                    conn.executemany(
                        "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'agent')",
                        ((eid, tid) for eid in eids),
                    )
                    for eid in eids:
                        touched_fields_by_eid.setdefault(eid, set()).add("tags")
                    affected_entry_ids.update(eids)
                    applied_actions += 1

                elif act_type == "note":
                    eids = [int(x) for x in (act.get("entry_ids") or []) if str(int(x)) in valid_snapshots]
                    note_text = str(act.get("note") or "").strip()
                    mode = act.get("mode") or "replace"
                    if not eids:
                        continue
                    for i in range(0, len(eids), 500):
                        chunk = eids[i : i + 500]
                        ph = ",".join("?" for _ in chunk)
                        erows = conn.execute(
                            f"SELECT id, name, rel_path, note FROM active_entries WHERE id IN ({ph})",
                            chunk,
                        ).fetchall()
                        updates = []
                        for er in erows:
                            existing = (er["note"] or "").strip()
                            if mode == "append" and existing:
                                new_note = existing if (note_text and note_text in existing) else (
                                    f"{existing}\n{note_text}" if note_text else existing
                                )
                            else:
                                new_note = note_text
                            py_full, py_abbr = build_search_pinyin(er["name"], er["rel_path"], new_note)
                            updates.append((new_note, py_full, py_abbr, int(er["id"])))
                        if updates:
                            conn.executemany(
                                "UPDATE entries SET note = ?, pinyin_full = ?, pinyin_abbr = ? WHERE id = ?",
                                updates,
                            )
                    for eid in eids:
                        touched_fields_by_eid.setdefault(eid, set()).add("note")
                    affected_entry_ids.update(eids)
                    applied_actions += 1

                elif act_type == "star":
                    eids = [int(x) for x in (act.get("entry_ids") or []) if str(int(x)) in valid_snapshots]
                    starred = int(bool(act.get("starred", True)))
                    if not eids:
                        continue
                    for i in range(0, len(eids), 500):
                        chunk = eids[i : i + 500]
                        ph = ",".join("?" for _ in chunk)
                        conn.execute(
                            f"""
                            UPDATE entries SET starred = ?
                            WHERE id IN ({ph})
                              AND missing_since IS NULL
                              AND mount_id IN (SELECT id FROM mounts WHERE enabled = 1)
                            """,
                            [starred, *chunk],
                        )
                    for eid in eids:
                        touched_fields_by_eid.setdefault(eid, set()).add("starred")
                    affected_entry_ids.update(eids)
                    applied_actions += 1

                elif act_type == "collection":
                    cname = str(act.get("name") or "").strip()
                    if not cname:
                        continue
                    icon = str(act.get("icon") or "layers")
                    description = str(act.get("description") or "").strip()
                    rules_json = json.dumps(act.get("rules") or {}, ensure_ascii=False)
                    existing_col = conn.execute(
                        "SELECT id, name, icon, description, rules_json FROM smart_collections WHERE name = ?",
                        (cname,),
                    ).fetchone()
                    if existing_col:
                        cid = int(existing_col["id"])
                        # Keep ONLY the first pre-proposal snapshot for this collection (M2).
                        if cid not in created_collection_ids and cid not in previous_collections_by_id:
                            previous_collections_by_id[cid] = dict(existing_col)
                        conn.execute(
                            "UPDATE smart_collections SET icon = ?, description = ?, rules_json = ? WHERE id = ?",
                            (icon, description, rules_json, cid),
                        )
                    else:
                        cur = conn.execute(
                            """
                            INSERT INTO smart_collections (name, icon, description, rules_json, created_at)
                            VALUES (?, ?, ?, ?, ?)
                            """,
                            (cname, icon, description, rules_json, now),
                        )
                        created_collection_ids.append(int(cur.lastrowid or 0))
                        created_collections.append(cname)
                    applied_actions += 1

            # Capture exact after-state for field-level conflict-safe revert (H3).
            after_affected = _capture_entries(sorted(affected_entry_ids)) if affected_entry_ids else {}
            revert_entries: dict[str, dict[str, Any]] = {}
            for eid in affected_entry_ids:
                key = str(eid)
                before_state = valid_snapshots.get(key)
                after_state = after_affected.get(key)
                if not before_state or not after_state:
                    continue
                field_diffs: dict[str, dict[str, Any]] = {}
                for field in sorted(touched_fields_by_eid.get(eid, set())):
                    if before_state[field] != after_state[field]:
                        field_diffs[field] = {
                            "before": before_state[field],
                            "after": after_state[field],
                        }
                if field_diffs:
                    revert_entries[key] = {
                        "identity": after_state["identity"],
                        "fields": field_diffs,
                    }

            created_collections_snap: list[dict[str, Any]] = []
            for cid in created_collection_ids:
                crow = conn.execute(
                    "SELECT id, name, icon, description, rules_json FROM smart_collections WHERE id = ?",
                    (cid,),
                ).fetchone()
                if crow:
                    created_collections_snap.append(dict(crow))

            updated_collections_snap: list[dict[str, Any]] = []
            for cid, prev_col in previous_collections_by_id.items():
                crow = conn.execute(
                    "SELECT id, name, icon, description, rules_json FROM smart_collections WHERE id = ?",
                    (cid,),
                ).fetchone()
                updated_collections_snap.append(
                    {
                        "id": cid,
                        "before": prev_col,
                        "after": dict(crow) if crow else None,
                    }
                )

            public_result = {
                "applied_actions": applied_actions,
                "affected_entries": len(affected_entry_ids),
                "skipped_entries": skipped_entries,
                "created_collections": created_collections,
                "created_tags": created_tags,
            }
            stored_result = {
                **public_result,
                "_revert_snapshot": {
                    "entries": revert_entries,
                    "created_tag_ids": created_tag_ids,
                    "created_collections": created_collections_snap,
                    "updated_collections": updated_collections_snap,
                },
            }
            conn.execute(
                """
                UPDATE agent_proposals
                SET status = 'applied', applied_result_json = ?, decided_at = ?
                WHERE id = ?
                """,
                (json.dumps(stored_result, ensure_ascii=False), now, proposal_id),
            )
            updated = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
        assert updated is not None
        self.log_activity(
            "agent_proposal_applied",
            f"采纳 Agent 提案「{updated['title']}」：执行 {applied_actions} 项动作，影响 {len(affected_entry_ids)} 条档案",
        )
        return self._serialize_proposal(updated), public_result

    def revert_agent_proposal(self, proposal_id: int) -> tuple[dict[str, Any], int, int, int]:
        """Field-level, conflict-safe revert of an applied proposal (H3, M2, M4)."""
        now = time.time()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
            if not row:
                raise LookupError("提案不存在")
            if row["status"] != "applied":
                raise ValueError(f"仅已采纳提案可回滚（当前状态：{row['status']}）")
            stored = json.loads(row["applied_result_json"] or "{}")
            snap = stored.get("_revert_snapshot") or {}
            entry_snaps: dict[str, dict[str, Any]] = snap.get("entries") or {}
            known_tags = {int(r[0]) for r in conn.execute("SELECT id FROM tags").fetchall()}
            restored_entries = 0
            skipped_conflicts = 0

            for eid_str, state in entry_snaps.items():
                eid = int(eid_str)
                erow = conn.execute(
                    """
                    SELECT e.id, e.name, e.rel_path, e.file_key, e.size, e.mtime, e.quick_hash, e.starred, e.note
                    FROM active_entries e
                    JOIN mounts m ON m.id = e.mount_id
                    WHERE m.enabled = 1 AND e.id = ?
                    """,
                    (eid,),
                ).fetchone()
                if not erow:
                    skipped_conflicts += 1
                    continue

                expected_identity = state.get("identity")
                if expected_identity is not None and self._entry_identity(erow) != expected_identity:
                    skipped_conflicts += 1
                    continue

                fields = state.get("fields") or {}
                entry_changed = False

                if "starred" in fields:
                    diff = fields["starred"]
                    if int(erow["starred"]) == int(diff["after"]):
                        conn.execute("UPDATE entries SET starred = ? WHERE id = ?", (int(diff["before"]), eid))
                        entry_changed = True
                    else:
                        skipped_conflicts += 1

                if "note" in fields:
                    diff = fields["note"]
                    if str(erow["note"] or "") == str(diff["after"] or ""):
                        old_note = str(diff["before"] or "")
                        py_full, py_abbr = build_search_pinyin(erow["name"], erow["rel_path"], old_note)
                        conn.execute(
                            "UPDATE entries SET note = ?, pinyin_full = ?, pinyin_abbr = ? WHERE id = ?",
                            (old_note, py_full, py_abbr, eid),
                        )
                        entry_changed = True
                    else:
                        skipped_conflicts += 1

                if "tags" in fields:
                    diff = fields["tags"]
                    cur_tags = self._normalize_tag_pairs(
                        [
                            [int(tr["tag_id"]), str(tr["source"])]
                            for tr in conn.execute(
                                "SELECT tag_id, source FROM entry_tags WHERE entry_id = ?", (eid,)
                            ).fetchall()
                        ]
                    )
                    expected_after = self._normalize_tag_pairs(diff["after"])
                    before_pairs = self._normalize_tag_pairs(diff["before"])
                    before_tids = {int(tid) for tid, _ in before_pairs}
                    if cur_tags == expected_after and before_tids <= known_tags:
                        conn.execute("DELETE FROM entry_tags WHERE entry_id = ?", (eid,))
                        if before_pairs:
                            conn.executemany(
                                "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, ?)",
                                ((eid, int(tid), str(source)) for tid, source in before_pairs),
                            )
                        entry_changed = True
                    else:
                        skipped_conflicts += 1

                if entry_changed:
                    restored_entries += 1

            # Revert created collections only if untouched since apply.
            removed_collections = 0
            for csnap in snap.get("created_collections") or []:
                cid = int(csnap["id"])
                crow = conn.execute(
                    "SELECT id, name, icon, description, rules_json FROM smart_collections WHERE id = ?",
                    (cid,),
                ).fetchone()
                if not crow:
                    continue
                if dict(crow) == csnap:
                    cur = conn.execute("DELETE FROM smart_collections WHERE id = ?", (cid,))
                    removed_collections += cur.rowcount
                else:
                    skipped_conflicts += 1

            # Revert updated collections only if untouched since apply.
            for usnap in snap.get("updated_collections") or []:
                cid = int(usnap["id"])
                before_col = usnap.get("before")
                after_col = usnap.get("after")
                crow = conn.execute(
                    "SELECT id, name, icon, description, rules_json FROM smart_collections WHERE id = ?",
                    (cid,),
                ).fetchone()
                if not crow or not before_col:
                    continue
                if after_col is None or dict(crow) == after_col:
                    conn.execute(
                        "UPDATE smart_collections SET icon = ?, description = ?, rules_json = ? WHERE id = ?",
                        (
                            before_col["icon"],
                            before_col["description"],
                            before_col["rules_json"],
                            cid,
                        ),
                    )
                else:
                    skipped_conflicts += 1

            # Clean up proposal-created tags only when no entries still reference them (M4).
            for tid in snap.get("created_tag_ids") or []:
                ref = conn.execute(
                    "SELECT 1 FROM entry_tags WHERE tag_id = ? LIMIT 1", (int(tid),)
                ).fetchone()
                if not ref:
                    conn.execute(
                        "DELETE FROM tags WHERE id=? AND NOT EXISTS "
                        "(SELECT 1 FROM auto_tag_rules WHERE tag_id=tags.id)", (int(tid),)
                    )

            public_stored = {k: v for k, v in stored.items() if not k.startswith("_")}
            public_stored["reverted_entries"] = restored_entries
            public_stored["removed_collections"] = removed_collections
            public_stored["skipped_conflicts"] = skipped_conflicts
            conn.execute(
                """
                UPDATE agent_proposals
                SET status = 'reverted', applied_result_json = ?, decided_at = ?
                WHERE id = ?
                """,
                (json.dumps(public_stored, ensure_ascii=False), now, proposal_id),
            )
            updated = conn.execute("SELECT * FROM agent_proposals WHERE id = ?", (proposal_id,)).fetchone()
        assert updated is not None
        self.log_activity(
            "agent_proposal_reverted",
            f"回滚 Agent 提案「{updated['title']}」：恢复 {restored_entries} 条档案"
            + (f"，跳过 {skipped_conflicts} 项冲突" if skipped_conflicts else ""),
        )
        return self._serialize_proposal(updated), restored_entries, removed_collections, skipped_conflicts
