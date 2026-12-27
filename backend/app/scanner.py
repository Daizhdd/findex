from __future__ import annotations

import fnmatch
import hashlib
import os
import stat
import threading
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Callable

from .classifier import classify_extension, suggest_auto_tags
from .config import (
    DEFAULT_IGNORE_DIRS,
    PROJECT_MARKER_EXTS,
    PROJECT_MARKER_FILES,
    TEMP_FILE_EXTENSIONS,
    TEMP_FILE_PREFIXES,
    THUMB_DIR,
)
from .db import Database

QUICK_HASH_CHUNK = 32 * 1024  # 32 KB head + 32 KB tail


class ScanCancelledError(Exception):
    """Raised when an asynchronous background scan is cancelled by the user."""


def compute_quick_hash(path: Path, size: int) -> str:
    """Fast non-destructive fingerprint: size + head 32KB + tail 32KB."""
    if size <= 0:
        return ""
    h = hashlib.sha256()
    h.update(str(size).encode("ascii"))
    try:
        with path.open("rb") as f:
            head = f.read(QUICK_HASH_CHUNK)
            h.update(head)
            if size > QUICK_HASH_CHUNK:
                f.seek(max(0, size - QUICK_HASH_CHUNK))
                tail = f.read(QUICK_HASH_CHUNK)
                h.update(tail)
        return h.hexdigest()
    except OSError:
        return ""


def compute_full_hash(path: Path) -> str:
    """Full SHA-256 hash used only on duplicate candidates."""
    h = hashlib.sha256()
    try:
        with path.open("rb") as f:
            while True:
                chunk = f.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return ""


def _matches_ignore(name: str, rel_path: str, extra_patterns: list[str]) -> bool:
    if name in DEFAULT_IGNORE_DIRS:
        return True
    if name.startswith(".findex"):
        return True
    lower_name = name.lower()
    lower_rel = rel_path.replace("\\", "/").lower()
    for pat in extra_patterns:
        if not pat:
            continue
        lower_pat = pat.replace("\\", "/").lower()
        if (
            fnmatch.fnmatch(name, pat)
            or fnmatch.fnmatch(rel_path, pat)
            or fnmatch.fnmatchcase(lower_name, lower_pat)
            or fnmatch.fnmatchcase(lower_rel, lower_pat)
        ):
            return True
    return False


def _is_temp_file(name: str, ext: str) -> bool:
    lower_name = name.lower()
    if lower_name.startswith(TEMP_FILE_PREFIXES):
        return True
    if ext.lower() in TEMP_FILE_EXTENSIONS:
        return True
    return False


def detect_project_type(dir_path: Path) -> str | None:
    """Inspect direct children of dir_path to decide if it is an atomic project/app unit."""
    with os.scandir(dir_path) as entries:
        return _project_marker(entries)


def _project_marker(it) -> str | None:
    has_exe = False
    has_dll = False
    for entry in it:
        name = entry.name
        if name == ".findex-unit" or name == ".organizeignore":
            return "protected-unit"
        if name in PROJECT_MARKER_FILES:
            return PROJECT_MARKER_FILES[name]
        ext = Path(name).suffix.lower()
        if ext in PROJECT_MARKER_EXTS:
            return PROJECT_MARKER_EXTS[ext]
        if ext == ".exe":
            has_exe = True
        elif ext == ".dll":
            has_dll = True
    if has_exe and has_dll:
        return "portable-app"
    return None


def _entry_stat(entry: os.DirEntry) -> os.stat_result:
    # Windows DirEntry.stat may return zero for st_ino, st_dev and st_nlink.
    if os.name == "nt":
        return os.stat(entry.path, follow_symlinks=False)
    return entry.stat(follow_symlinks=False)


def _is_link(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or (
        os.name == "nt" and getattr(st, "st_reparse_tag", None) == stat.IO_REPARSE_TAG_MOUNT_POINT
    )


def _file_key(st: os.stat_result) -> str:
    """File ID + version; hard links and devices without reliable IDs are never guessed."""
    if not st.st_ino or st.st_nlink != 1 or not st.st_size:
        return ""
    birth = getattr(st, "st_birthtime_ns", "")
    return f"{st.st_dev}:{st.st_ino}:{birth}:{st.st_size}:{st.st_mtime_ns}"


def is_index_artifact(path: Path, db_path: Path) -> bool:
    if path.name.lower().endswith(".findexpack"):
        return True
    # A user may mount a parent of Findex itself. Never index/watch our own
    # SQLite writes, sidecar files, local runtime token files, or thumbnail cache.
    if path.is_relative_to(THUMB_DIR):
        return True
    if path.parent == db_path.parent:
        if path.name.lower().startswith(".findex-"):
            return True
        if path.name in {
            db_path.name,
            db_path.name + "-wal",
            db_path.name + "-shm",
            db_path.name + "-journal",
            "runtime.json",
        } or path.name.startswith("runtime.json."):
            return True
    return False


def _summarize_project_dir(
    dir_path: Path,
    extra_patterns: list[str],
    db_path: Path,
    cancel_event: threading.Event | None = None,
    children: list[os.DirEntry] | None = None,
) -> tuple[int, int, float]:
    """Bubble up errors instead of replacing a complete summary with a partial size."""
    total_size = file_count = 0
    latest_mtime = dir_path.stat().st_mtime
    stack = [dir_path]
    while stack:
        if cancel_event and cancel_event.is_set():
            raise ScanCancelledError("扫描已取消")
        current = stack.pop()
        source = nullcontext(children) if current == dir_path and children is not None else os.scandir(current)
        with source as it:
            for entry in it:
                if cancel_event and (file_count & 63) == 0 and cancel_event.is_set():
                    raise ScanCancelledError("扫描已取消")
                path = Path(entry.path)
                if is_index_artifact(path, db_path) or _matches_ignore(
                    entry.name, str(path.relative_to(dir_path)), extra_patterns
                ):
                    continue
                st = _entry_stat(entry)
                if _is_link(st):
                    continue
                if stat.S_ISDIR(st.st_mode):
                    stack.append(path)
                elif stat.S_ISREG(st.st_mode):
                    total_size += st.st_size
                    file_count += 1
                    latest_mtime = max(latest_mtime, st.st_mtime)
    return total_size, file_count, latest_mtime


def refresh_modified(db: Database, mount_id: int, paths: set[Path]) -> bool:
    """Fast path for edits to known regular files. Structural changes require reconciliation."""
    from .actions import ensure_entry_safe_path
    from .auto_tag_rules import apply_scan

    with db.scan_lock(mount_id):
        mount = db.get_mount(mount_id)
        if not mount or not mount["enabled"] or mount["scan_error"] or mount["sync_mode"] != "realtime":
            return False
        with db.read_snapshot() as conn:
            rows = conn.execute(
                "SELECT id,path FROM active_entries WHERE mount_id=? AND is_project=0 AND path IN "
                f"({','.join('?' for _ in paths)})", [mount_id, *map(str, paths)]
            ).fetchall()
        if len(rows) != len(paths):
            return False
        now = time.time()
        updates, delta = [], 0
        try:
            for row in rows:
                item, path = ensure_entry_safe_path(db, row["id"])
                if path != Path(row["path"]) or is_index_artifact(path, db.db_path):
                    return False
                st = path.stat(follow_symlinks=False)
                if _is_link(st) or not stat.S_ISREG(st.st_mode):
                    return False
                digest = compute_quick_hash(path, st.st_size)
                if st.st_size and not digest:
                    return False
                after = path.stat()
                if not os.path.samestat(st, after) or (st.st_size, st.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    return False
                delta += st.st_size - item["size"]
                updates.append((st.st_size, st.st_mtime, st.st_ctime, _file_key(st), digest, now, row["id"]))
        except (OSError, RuntimeError):
            return False
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.executemany("UPDATE entries SET size=?,mtime=?,ctime=?,file_key=?,quick_hash=?,"
                             "full_hash='',indexed_at=? WHERE id=?", updates)
            apply_scan(db, conn, mount_id, {row["path"] for row in rows})
            conn.execute("UPDATE mounts SET total_size=total_size+?,last_scan_attempt_at=?,last_scanned_at=? "
                         "WHERE id=?", (delta, now, now, mount_id))
        return True


def scan_mount(
    db: Database,
    mount_id: int,
    *,
    background: bool = False,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    """Serialize the entire walk and commit, not just the final SQLite write."""
    with db.scan_lock(mount_id):
        mount = db.get_mount(mount_id)
        if not mount:
            raise ValueError(f"Mount {mount_id} not found")
        if background and not mount["enabled"]:
            return {"mount_id": mount_id, "skipped": True}
        try:
            if progress_cb is None and cancel_event is None:
                return _scan_locked(db, mount, background)
            return _scan_locked(
                db,
                mount,
                background,
                progress_cb=progress_cb,
                cancel_event=cancel_event,
            )
        except ScanCancelledError:
            raise
        except OSError as exc:
            db.record_scan_failure(mount_id, str(exc))
            if not background or str(exc) != mount["scan_error"]:
                db.log_activity("scan_failed", f"扫描「{mount['name']}」失败，保留原索引", str(exc))
            raise


def _scan_locked(
    db: Database,
    mount: dict[str, Any],
    background: bool,
    *,
    progress_cb: Callable[[dict[str, Any]], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    mount_id = mount["id"]
    root = Path(mount["path"])
    if not root.is_dir():
        raise FileNotFoundError(f"目录不存在或不可访问：{root}")
    if root.resolve(strict=True) != root:
        raise OSError("挂载目录指向已改变，保留原索引")
    db.check_mount_overlap(mount_id, root)
    db_path = db.db_path.resolve()
    fold_projects: bool = bool(mount["fold_projects"])
    extra_patterns: list[str] = list(mount.get("ignore_patterns") or [])

    records: list[dict[str, Any]] = []
    auto_tag_queue: list[tuple[str, list[tuple[str, str]]]] = []
    file_count = 0
    project_count = 0
    total_size = 0

    error_count = 0
    first_error = ""
    last_progress_at = 0.0

    def emit_progress(current_dir: Path, *, force: bool = False) -> None:
        nonlocal last_progress_at
        if progress_cb is None:
            return
        now = time.monotonic()
        if not force and (now - last_progress_at) < 0.15:
            return
        last_progress_at = now
        progress_cb(
            {
                "current_dir": str(current_dir),
                "scanned_files": file_count,
                "folded_projects": project_count,
                "total_size": total_size,
                "error_count": error_count,
            }
        )

    def note_error(path: Path, exc: OSError) -> None:
        nonlocal error_count, first_error
        error_count += 1
        if not first_error:
            first_error = f"{path.relative_to(root)}：{exc}"

    # Iterative BFS/DFS traversal. Root directory itself is never folded.
    stack: list[Path] = [root]
    emit_progress(root, force=True)
    while stack:
        if cancel_event and cancel_event.is_set():
            raise ScanCancelledError("扫描已取消")
        current = stack.pop()
        emit_progress(current)
        try:
            # Only retain one level. Reuse the probe for both ordinary and folded directories.
            with os.scandir(current) as it:
                if fold_projects and current != root:
                    children = []
                    for child in it:
                        if cancel_event and len(children) % 64 == 0 and cancel_event.is_set():
                            raise ScanCancelledError("扫描已取消")
                        children.append(child)
                    proj_type = _project_marker(children)
                    if proj_type:
                        st = current.stat()
                        p_size, p_files, p_mtime = _summarize_project_dir(
                            current, extra_patterns, db_path, cancel_event=cancel_event, children=children
                        )
                        records.append({
                            "path": str(current), "rel_path": current.relative_to(root).as_posix(),
                            "parent_dir": str(current.parent), "name": current.name, "ext": "",
                            "is_project": True, "project_type": proj_type, "project_file_count": p_files,
                            "category": "project", "size": p_size, "mtime": p_mtime or st.st_mtime,
                            "ctime": st.st_ctime, "quick_hash": "",
                        })
                        tags = suggest_auto_tags(current.name, "", True, proj_type)
                        if tags:
                            auto_tag_queue.append((str(current), tags))
                        project_count += 1
                        total_size += p_size
                        continue
                else:
                    children = it
                for entry in children:
                    if cancel_event and ((file_count + project_count) & 31) == 0 and cancel_event.is_set():
                        raise ScanCancelledError("扫描已取消")
                    name = entry.name
                    entry_path = Path(entry.path)
                    rel_path = str(entry_path.relative_to(root))
                    if is_index_artifact(entry_path, db_path) or _matches_ignore(
                        name, rel_path, extra_patterns
                    ):
                        continue
                    try:
                        st = _entry_stat(entry)
                        if _is_link(st):
                            continue
                        if stat.S_ISDIR(st.st_mode):
                            stack.append(entry_path)
                        elif stat.S_ISREG(st.st_mode):
                            ext = entry_path.suffix.lower()
                            if _is_temp_file(name, ext):
                                continue
                            size = st.st_size
                            qhash = compute_quick_hash(entry_path, size)
                            if size and not qhash:
                                raise OSError("无法读取文件指纹")
                            cat = classify_extension(ext, is_project=False)
                            rec = {
                                "path": str(entry_path),
                                "rel_path": rel_path.replace("\\", "/"),
                                "parent_dir": str(current),
                                "name": name,
                                "ext": ext,
                                "is_project": False,
                                "project_type": "",
                                "project_file_count": 0,
                                "category": cat,
                                "size": size,
                                "mtime": st.st_mtime,
                                "ctime": st.st_ctime,
                                "quick_hash": qhash,
                                "file_key": _file_key(st),
                            }
                            records.append(rec)
                            tags = suggest_auto_tags(name, ext, False, "")
                            if tags:
                                auto_tag_queue.append((rec["path"], tags))
                            file_count += 1
                            total_size += size
                            if (file_count & 31) == 0:
                                emit_progress(current)
                    except ScanCancelledError:
                        raise
                    except OSError as exc:
                        note_error(entry_path, exc)
        except ScanCancelledError:
            raise
        except OSError as exc:
            note_error(current, exc)

    if cancel_event and cancel_event.is_set():
        raise ScanCancelledError("扫描已取消")
    emit_progress(root, force=True)

    error = f"扫描不完整，保留未读取的索引。首个错误：{first_error}" if error_count else ""
    _, removed = db.upsert_entries_for_mount(
        mount_id, records, error_count=error_count, error=error, auto_tags=auto_tag_queue
    )
    duration_ms = int((time.perf_counter() - t0) * 1000)
    if not background or error != mount["scan_error"]:
        db.log_activity(
            "scan_partial" if error_count else "scan_completed",
            f"扫描「{mount['name']}」{'不完整' if error_count else '完成'}："
            f"{file_count} 个文件，{project_count} 个折叠项目",
            error or f"耗时 {duration_ms}ms，隐藏失联记录 {removed} 条",
        )
    return {
        "mount_id": mount_id,
        "partial": bool(error_count),
        "error_count": error_count,
        **({"error": error} if error else {}),
        "scanned_files": file_count,
        "folded_projects": project_count,
        "removed_entries": removed,
        "total_size": total_size,
        "duration_ms": duration_ms,
    }


DUPLICATE_GROUP_LIMIT = 100


def _verified_hash(item: dict[str, Any]) -> str:
    # A same-size edit in the middle can preserve both mtime and quick_hash.
    # A cached SHA-256 therefore cannot prove equality at checkup time.
    try:
        path = Path(item["path"]).resolve(strict=True)
        path.relative_to(Path(item["mount_path"]).resolve(strict=True))
        before = path.stat()
        if not path.is_file() or before.st_size != item["size"] or before.st_mtime != item["mtime"]:
            return ""
        digest = compute_full_hash(path)
        after = path.stat()
        if (not os.path.samestat(before, after) or before.st_size != after.st_size
                or before.st_mtime_ns != after.st_mtime_ns or before.st_ctime_ns != after.st_ctime_ns):
            return ""
        return digest
    except (OSError, RuntimeError, ValueError):
        return ""


def resolve_exact_duplicates(
    db: Database, *, full: bool = False, coverage: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Verify candidates freshly; never report an unreadable file as a match."""
    candidates = db.get_duplicate_candidates(limit=-1 if full else DUPLICATE_GROUP_LIMIT + 1)
    truncated = not full and len(candidates) > DUPLICATE_GROUP_LIMIT
    if truncated:
        candidates.pop()
    skipped = db.count_unfingerprinted_files()
    confirmed: list[dict[str, Any]] = []
    for group in candidates:
        by_full_hash: dict[str, list[dict[str, Any]]] = {}
        for item in group:
            fhash = _verified_hash(item)
            if not fhash:
                skipped += 1
                continue
            item["full_hash"] = fhash
            by_full_hash.setdefault(fhash, []).append(item)

        for fhash, dup_items in by_full_hash.items():
            if len(dup_items) > 1:
                unit_size = int(dup_items[0]["size"])
                confirmed.append(
                    {
                        "hash": fhash,
                        "size": unit_size,
                        "wasted_size": unit_size * (len(dup_items) - 1),
                        "count": len(dup_items),
                        "items": dup_items,
                    }
                )
    confirmed.sort(key=lambda x: x["wasted_size"], reverse=True)
    if coverage is not None:
        coverage.update(checked_groups=len(candidates), truncated=truncated, skipped_files=skipped)
    return confirmed
