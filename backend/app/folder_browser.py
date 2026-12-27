"""Virtual folders derived only from the active entries in one index snapshot."""
from __future__ import annotations

import json
import re
from collections import defaultdict
from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:
    from .db import Database
    from .models import FolderQuery


def normalize_folder(folder: str) -> str:
    if not folder:
        return ""
    path = folder.replace("\\", "/")
    if (len(path) > 32767 or re.search(r'[:*?"<>|\x00-\x1f]', path)
            or any(not part or part.endswith((" ", ".")) for part in path.split("/"))):
        raise ValueError("请输入挂载目录下的有效相对路径，不允许绝对路径、盘符或上级跳转")
    return path


def folder_predicates(folder: str, recursive: bool) -> Iterator[tuple[str, str | int]]:
    folder = normalize_folder(folder)
    # Include the boundary slash, and compare literally (%, _ and case matter).
    prefix = folder + "/" if folder else ""
    path = "replace(e.rel_path, char(92), '/')"
    if prefix:
        yield f"instr({path}, ?) = 1", prefix
    if not recursive:
        yield f"instr(substr({path}, ?), '/') = 0", len(prefix) + 1


def folder_summary(db: Database, mount_id: int, params: FolderQuery) -> dict:
    folder = params.folder
    prefix = folder + "/" if folder else ""
    children = {}
    subfolders = defaultdict(set)
    direct_count = direct_bytes = 0
    with db.read_snapshot() as conn:
        mount = conn.execute("SELECT name, enabled FROM mounts WHERE id=?", (mount_id,)).fetchone()
        if not mount:
            raise LookupError("挂载目录不存在")
        if not mount["enabled"]:
            raise PermissionError("挂载目录已停用")
        rules = None
        if params.collection_id is not None:
            row = conn.execute(
                "SELECT rules_json FROM smart_collections WHERE id=?", (params.collection_id,)
            ).fetchone()
            if not row:
                raise LookupError("智能合集不存在")
            rules = json.loads(row["rules_json"])

        # Even in direct-only mode, matching descendants must remain navigable.
        query = db.entry_query(
            conn, mount_id=mount_id, rules=rules,
            **params.model_dump(exclude={"folder_recursive", "collection_id"}),
        )
        # Stream two columns, retaining only the next two directory levels.
        rows = conn.execute(f"SELECT e.rel_path, e.size {query.from_sql}", query.params)
        for path, size in rows:
            name, slash, tail = path.replace("\\", "/")[len(prefix):].partition("/")
            if not slash:
                direct_count += 1
                direct_bytes += size
                continue
            if name not in children:
                children[name] = dict(name=name, rel_path=prefix + name, count=0, bytes=0, direct_count=0)
            child = children[name]
            child["count"] += 1
            child["bytes"] += size
            nested, slash, _ = tail.partition("/")
            if slash:
                subfolders[name].add(nested)
            else:
                child["direct_count"] += 1

    breadcrumbs = [{"name": mount["name"], "rel_path": ""}]
    if folder:
        path = ""
        for name in folder.split("/"):
            path = f"{path}/{name}" if path else name
            breadcrumbs.append({"name": name, "rel_path": path})
    for name, child in children.items():
        child["subfolder_count"] = len(subfolders.get(name, ()))
    folders = sorted(children.values(), key=lambda item: (-item["bytes"], -item["count"], item["name"]))
    return {
        "mount_id": mount_id, "folder": folder, "breadcrumbs": breadcrumbs, "folders": folders,
        "count": direct_count + sum(item["count"] for item in folders),
        "bytes": direct_bytes + sum(item["bytes"] for item in folders),
        "direct_count": direct_count, "direct_bytes": direct_bytes, "subfolder_count": len(folders),
    }
