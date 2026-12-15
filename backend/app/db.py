from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from weakref import WeakValueDictionary

from .config import DB_PATH, DEFAULT_SMART_COLLECTIONS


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


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._scan_locks: WeakValueDictionary[int, threading.RLock] = WeakValueDictionary()
        self.init_db()

    def scan_lock(self, mount_id: int) -> threading.RLock:
        """Serialize watcher, HTTP and mount settings changes without locking other mounts."""
        with self._lock:
            return self._scan_locks.setdefault(mount_id, threading.RLock())

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self.db_path), timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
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
            for table, changes in (
                ("entries", {"missing_since": "REAL", "file_key": "TEXT NOT NULL DEFAULT ''"}),
                ("mounts", {
                    "last_scan_attempt_at": "REAL",
                    "scan_error_count": "INTEGER NOT NULL DEFAULT 0",
                    "scan_error": "TEXT NOT NULL DEFAULT ''",
                }),
            ):
                columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
                for column, definition in changes.items():
                    if column not in columns:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            conn.execute(
                "CREATE VIEW IF NOT EXISTS active_entries AS "
                "SELECT * FROM entries WHERE missing_since IS NULL"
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
    ) -> dict[str, Any]:
        norm_path = str(Path(path).resolve())
        display_name = (name or "").strip() or Path(norm_path).name or norm_path
        patterns_json = json.dumps(ignore_patterns or [], ensure_ascii=False)
        now = time.time()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            for existing in conn.execute("SELECT name, path FROM mounts"):
                if _overlap(Path(norm_path), existing["path"]):
                    raise ValueError(f"与已挂载的「{existing['name']}」相同或存在父子关系")
            cur = conn.execute(
                """
                INSERT INTO mounts (path, name, enabled, fold_projects, ignore_patterns, created_at)
                VALUES (?, ?, 1, ?, ?, ?)
                """,
                (norm_path, display_name, int(fold_projects), patterns_json, now),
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
                    "SELECT id, path, file_key, quick_hash, missing_since FROM entries WHERE mount_id = ?",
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
                if old and rec["path"] not in existing and old["quick_hash"] == rec["quick_hash"]:
                    conn.execute("UPDATE entries SET path = ? WHERE id = ?", (rec["path"], old["id"]))
                    del existing[old["path"]]
                cur = conn.execute(
                    """
                    INSERT INTO entries (
                        mount_id, path, rel_path, parent_dir, name, ext,
                        is_project, project_type, project_file_count,
                        category, size, mtime, ctime, quick_hash, indexed_at, file_key
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
        placeholders = ",".join("?" for _ in ids)
        rows = conn.execute(
            f"""
            SELECT et.entry_id, t.id, t.name, t.color, et.source
            FROM entry_tags et
            JOIN tags t ON t.id = et.tag_id
            WHERE et.entry_id IN ({placeholders})
            ORDER BY t.name ASC
            """,
            ids,
        ).fetchall()
        tag_map: dict[int, list[dict[str, Any]]] = {}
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
            sets = ", ".join(f"{k} = ?" for k in fields)
            with self.connect() as conn:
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

        if rules:
            cats = rules.get("categories") or []
            if cats:
                ph = ",".join("?" for _ in cats)
                where.append(f"e.category IN ({ph})")
                params.extend(cats)

            exts = [
                (x.lower() if x.startswith(".") else f".{x.lower()}")
                for x in (rules.get("exts") or [])
                if x.strip()
            ]
            if exts:
                ph = ",".join("?" for _ in exts)
                where.append(f"LOWER(e.ext) IN ({ph})")
                params.extend(exts)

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
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM active_entries WHERE id = ?", (entry_id,)).fetchone():
                return None
            conn.execute("DELETE FROM entry_tags WHERE entry_id = ?", (entry_id,))
            for tid in dict.fromkeys(tag_ids):
                conn.execute(
                    "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'manual')",
                    (entry_id, tid),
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
