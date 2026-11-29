from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from .config import DATA_DIR, DB_PATH, DEFAULT_SMART_COLLECTIONS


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


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.init_db()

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
        with self.connect() as conn:
            conn.execute(f"UPDATE mounts SET {sets} WHERE id = ?", values)
        return self.get_mount(mount_id)

    def delete_mount(self, mount_id: int) -> bool:
        mount = self.get_mount(mount_id)
        if not mount:
            return False
        with self.connect() as conn:
            conn.execute("DELETE FROM mounts WHERE id = ?", (mount_id,))
        self.log_activity("mount_removed", f"移除挂载目录「{mount['name']}」", mount["path"])
        return True

    def update_mount_stats(
        self, mount_id: int, file_count: int, project_count: int, total_size: int
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE mounts
                SET last_scanned_at = ?, file_count = ?, project_count = ?, total_size = ?
                WHERE id = ?
                """,
                (time.time(), file_count, project_count, total_size, mount_id),
            )

    # ---------- Entries ----------
    def upsert_entries_for_mount(
        self, mount_id: int, records: list[dict[str, Any]]
    ) -> tuple[int, int]:
        """Upsert scanned records for a mount and remove stale entries. Returns (upserted, removed)."""
        now = time.time()
        seen_paths: set[str] = set()
        with self.connect() as conn:
            for rec in records:
                seen_paths.add(rec["path"])
                conn.execute(
                    """
                    INSERT INTO entries (
                        mount_id, path, rel_path, parent_dir, name, ext,
                        is_project, project_type, project_file_count,
                        category, size, mtime, ctime, quick_hash, indexed_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(path) DO UPDATE SET
                        mount_id = excluded.mount_id,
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
                        quick_hash = CASE
                            WHEN entries.size != excluded.size OR entries.mtime != excluded.mtime
                            THEN excluded.quick_hash
                            ELSE COALESCE(NULLIF(entries.quick_hash, ''), excluded.quick_hash)
                        END,
                        full_hash = CASE
                            WHEN entries.size != excluded.size OR entries.mtime != excluded.mtime
                            THEN ''
                            ELSE entries.full_hash
                        END,
                        indexed_at = excluded.indexed_at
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
                    ),
                )

            existing_rows = conn.execute(
                "SELECT id, path FROM entries WHERE mount_id = ?", (mount_id,)
            ).fetchall()
            stale_ids = [r["id"] for r in existing_rows if r["path"] not in seen_paths]
            if stale_ids:
                chunk_size = 500
                for i in range(0, len(stale_ids), chunk_size):
                    chunk = stale_ids[i : i + chunk_size]
                    placeholders = ",".join("?" for _ in chunk)
                    conn.execute(f"DELETE FROM entries WHERE id IN ({placeholders})", chunk)
        return len(records), len(stale_ids)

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
                FROM entries e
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
                    f"UPDATE entries SET {sets} WHERE id = ?",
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

        if q.strip():
            like = f"%{q.strip()}%"
            where.append(
                """(
                    e.name LIKE ? OR e.rel_path LIKE ? OR e.note LIKE ?
                    OR EXISTS (
                        SELECT 1 FROM entry_tags et2
                        JOIN tags t2 ON t2.id = et2.tag_id
                        WHERE et2.entry_id = e.id AND t2.name LIKE ?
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
                where.append("e.name LIKE ?")
                params.append(f"%{name_contains}%")

            path_contains = (rules.get("path_contains") or "").strip()
            if path_contains:
                where.append("e.path LIKE ?")
                params.append(f"%{path_contains}%")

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
                f"SELECT COUNT(*) AS cnt FROM entries e JOIN mounts m ON m.id = e.mount_id WHERE {where_sql}",
                params,
            ).fetchone()
            total = int(total_row["cnt"]) if total_row else 0

            rows = conn.execute(
                f"""
                SELECT e.*, m.name AS mount_name, m.path AS mount_path
                FROM entries e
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
                SELECT t.*, COUNT(et.entry_id) AS count
                FROM tags t
                LEFT JOIN entry_tags et ON et.tag_id = t.id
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
                SELECT t.*, COUNT(et.entry_id) AS count
                FROM tags t
                LEFT JOIN entry_tags et ON et.tag_id = t.id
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
            conn.execute("DELETE FROM entry_tags WHERE entry_id = ?", (entry_id,))
            for tid in dict.fromkeys(tag_ids):
                conn.execute(
                    "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'manual')",
                    (entry_id, tid),
                )
        return self.get_entry(entry_id)

    def ensure_auto_tags(self, entry_id: int, tag_specs: list[tuple[str, str]]) -> None:
        if not tag_specs:
            return
        with self.connect() as conn:
            for name, color in tag_specs:
                conn.execute(
                    "INSERT OR IGNORE INTO tags (name, color, created_at) VALUES (?, ?, ?)",
                    (name, color, time.time()),
                )
                row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
                if row:
                    conn.execute(
                        "INSERT OR IGNORE INTO entry_tags (entry_id, tag_id, source) VALUES (?, ?, 'auto')",
                        (entry_id, row["id"]),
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
                FROM entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1
                """
            ).fetchone()
            cat_rows = conn.execute(
                """
                SELECT e.category, COUNT(*) AS count, COALESCE(SUM(e.size), 0) AS size
                FROM entries e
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

    def get_duplicate_candidates(self) -> list[list[dict[str, Any]]]:
        """Return groups of non-project files sharing the same non-empty quick_hash and size > 0."""
        with self.connect() as conn:
            hash_rows = conn.execute(
                """
                SELECT e.quick_hash
                FROM entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1 AND e.is_project = 0 AND e.size > 0 AND e.quick_hash != ''
                GROUP BY e.quick_hash
                HAVING COUNT(*) > 1
                ORDER BY MAX(e.size) DESC
                LIMIT 100
                """
            ).fetchall()
            groups: list[list[dict[str, Any]]] = []
            for hr in hash_rows:
                rows = conn.execute(
                    """
                    SELECT e.*, m.name AS mount_name
                    FROM entries e
                    JOIN mounts m ON m.id = e.mount_id
                    WHERE m.enabled = 1 AND e.is_project = 0 AND e.quick_hash = ?
                    ORDER BY e.mtime ASC
                    """,
                    (hr["quick_hash"],),
                ).fetchall()
                groups.append([dict(r) for r in rows])
            return groups

    def get_largest_entries(self, limit: int = 20, include_projects: bool = False) -> list[dict[str, Any]]:
        proj_filter = "" if include_projects else "AND e.is_project = 0"
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT e.*, m.name AS mount_name
                FROM entries e
                JOIN mounts m ON m.id = e.mount_id
                WHERE m.enabled = 1 {proj_filter}
                ORDER BY e.size DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return self._attach_tags(conn, [dict(r) for r in rows])
