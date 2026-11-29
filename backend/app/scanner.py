from __future__ import annotations

import fnmatch
import hashlib
import os
import time
from pathlib import Path
from typing import Any

from .classifier import classify_extension, suggest_auto_tags
from .config import (
    DEFAULT_IGNORE_DIRS,
    PROJECT_MARKER_EXTS,
    PROJECT_MARKER_FILES,
    TEMP_FILE_EXTENSIONS,
    TEMP_FILE_PREFIXES,
)
from .db import Database

QUICK_HASH_CHUNK = 32 * 1024  # 32 KB head + 32 KB tail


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
    for pat in extra_patterns:
        if not pat:
            continue
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(rel_path, pat):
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
    has_exe = False
    has_dll = False
    try:
        with os.scandir(dir_path) as it:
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
    except OSError:
        return None
    if has_exe and has_dll:
        return "portable-app"
    return None


def _summarize_project_dir(dir_path: Path, extra_patterns: list[str]) -> tuple[int, int, float]:
    """Compute total size, file count, and latest mtime of a folded project directory."""
    total_size = 0
    file_count = 0
    latest_mtime = 0.0
    try:
        st = dir_path.stat()
        latest_mtime = st.st_mtime
    except OSError:
        pass

    stack = [dir_path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if name in DEFAULT_IGNORE_DIRS or name.startswith(".findex"):
                                continue
                            if any(fnmatch.fnmatch(name, p) for p in extra_patterns if p):
                                continue
                            stack.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            st = entry.stat(follow_symlinks=False)
                            total_size += st.st_size
                            file_count += 1
                            if st.st_mtime > latest_mtime:
                                latest_mtime = st.st_mtime
                    except OSError:
                        continue
        except OSError:
            continue
    return total_size, file_count, latest_mtime


def scan_mount(db: Database, mount_id: int) -> dict[str, Any]:
    """Perform a non-destructive read-only scan of a mounted root directory."""
    t0 = time.perf_counter()
    mount = db.get_mount(mount_id)
    if not mount:
        raise ValueError(f"Mount {mount_id} not found")

    root = Path(mount["path"])
    if not root.exists() or not root.is_dir():
        raise FileNotFoundError(f"Directory does not exist: {root}")

    fold_projects: bool = bool(mount["fold_projects"])
    extra_patterns: list[str] = list(mount.get("ignore_patterns") or [])

    records: list[dict[str, Any]] = []
    auto_tag_queue: list[tuple[str, list[tuple[str, str]]]] = []
    file_count = 0
    project_count = 0
    total_size = 0

    # Iterative BFS/DFS traversal. Root directory itself is never folded.
    stack: list[Path] = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    name = entry.name
                    entry_path = Path(entry.path)
                    try:
                        rel_path = str(entry_path.relative_to(root))
                    except ValueError:
                        rel_path = name

                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if _matches_ignore(name, rel_path, extra_patterns):
                                continue
                            if fold_projects:
                                proj_type = detect_project_type(entry_path)
                                if proj_type:
                                    p_size, p_files, p_mtime = _summarize_project_dir(
                                        entry_path, extra_patterns
                                    )
                                    st = entry.stat(follow_symlinks=False)
                                    rec = {
                                        "path": str(entry_path.resolve()),
                                        "rel_path": rel_path.replace("\\", "/"),
                                        "parent_dir": str(current.resolve()),
                                        "name": name,
                                        "ext": "",
                                        "is_project": True,
                                        "project_type": proj_type,
                                        "project_file_count": p_files,
                                        "category": "project",
                                        "size": p_size,
                                        "mtime": p_mtime or st.st_mtime,
                                        "ctime": st.st_ctime,
                                        "quick_hash": "",
                                    }
                                    records.append(rec)
                                    tags = suggest_auto_tags(name, "", True, proj_type)
                                    if tags:
                                        auto_tag_queue.append((rec["path"], tags))
                                    project_count += 1
                                    total_size += p_size
                                    continue
                            stack.append(entry_path)
                        elif entry.is_file(follow_symlinks=False):
                            ext = entry_path.suffix.lower()
                            if _is_temp_file(name, ext):
                                continue
                            if _matches_ignore(name, rel_path, extra_patterns):
                                continue
                            st = entry.stat(follow_symlinks=False)
                            size = st.st_size
                            qhash = compute_quick_hash(entry_path, size)
                            cat = classify_extension(ext, is_project=False)
                            rec = {
                                "path": str(entry_path.resolve()),
                                "rel_path": rel_path.replace("\\", "/"),
                                "parent_dir": str(current.resolve()),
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
                            }
                            records.append(rec)
                            tags = suggest_auto_tags(name, ext, False, "")
                            if tags:
                                auto_tag_queue.append((rec["path"], tags))
                            file_count += 1
                            total_size += size
                    except OSError:
                        continue
        except OSError:
            continue

    _, removed = db.upsert_entries_for_mount(mount_id, records)

    # Apply lightweight auto tags without overwriting manual tags
    if auto_tag_queue:
        with db.connect() as conn:
            path_to_id = {
                r["path"]: r["id"]
                for r in conn.execute(
                    "SELECT id, path FROM entries WHERE mount_id = ?", (mount_id,)
                ).fetchall()
            }
        for p, tag_specs in auto_tag_queue:
            eid = path_to_id.get(p)
            if eid is not None:
                db.ensure_auto_tags(eid, tag_specs)

    db.update_mount_stats(mount_id, file_count, project_count, total_size)
    duration_ms = int((time.perf_counter() - t0) * 1000)
    db.log_activity(
        "scan_completed",
        f"扫描「{mount['name']}」完成：{file_count} 个文件，{project_count} 个折叠项目",
        f"耗时 {duration_ms}ms，移除失效记录 {removed} 条",
    )
    return {
        "mount_id": mount_id,
        "scanned_files": file_count,
        "folded_projects": project_count,
        "removed_entries": removed,
        "total_size": total_size,
        "duration_ms": duration_ms,
    }


def resolve_exact_duplicates(db: Database) -> list[dict[str, Any]]:
    """Verify duplicate candidates using full SHA-256 and return confirmed duplicate groups."""
    candidate_groups = db.get_duplicate_candidates()
    confirmed: list[dict[str, Any]] = []
    for group in candidate_groups:
        by_full_hash: dict[str, list[dict[str, Any]]] = {}
        for item in group:
            p = Path(item["path"])
            if not p.exists():
                continue
            fhash = item.get("full_hash") or ""
            if not fhash:
                fhash = compute_full_hash(p)
                if fhash:
                    db.update_full_hash(item["id"], fhash)
                    item["full_hash"] = fhash
            if fhash:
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
    return confirmed
