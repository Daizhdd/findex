"""Read-only missing-file inventory and explicit, guarded annotation recovery."""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from .actions import ensure_entry_safe_path
from .annotation_transfer import write_annotations
from .scanner import _file_key, compute_quick_hash, is_index_artifact

ANNOTATED = """(e.starred OR e.note<>'' OR EXISTS(
    SELECT 1 FROM entry_tags et WHERE et.entry_id=e.id AND et.source<>'auto'))"""
COLUMNS = """e.id,e.name,e.path,e.rel_path,e.mount_id,m.name AS mount_name,
    e.is_project,e.size,e.mtime,e.missing_since,e.starred,e.note"""
FROM = "FROM entries e JOIN mounts m ON m.id=e.mount_id WHERE m.enabled=1"
CANDIDATE = """e.missing_since IS NULL AND e.is_project=0 AND e.size>0
    AND e.quick_hash<>'' AND e.quick_hash=? AND e.size=? AND (e.size<=65536 OR e.mtime=?)"""


class Choice(BaseModel):
    target: int = Field(gt=0)
    token: str | None = Field(default=None, max_length=80)


def _items(conn, rows):
    items = {r["id"]: {**dict(r), "tags": []} for r in rows}
    if items:
        for eid, name in conn.execute(
            "SELECT et.entry_id,t.name FROM entry_tags et JOIN tags t ON t.id=et.tag_id "
            "WHERE et.source<>'auto' AND et.entry_id IN (SELECT value FROM json_each(?)) ORDER BY t.name",
            (json.dumps(list(items)),),
        ):
            items[eid]["tags"].append(name)
    return list(items.values())


def _source(conn, eid):
    row = conn.execute(
        f"SELECT {COLUMNS},e.quick_hash,e.file_key {FROM} AND e.missing_since IS NOT NULL AND e.id=?",
        (eid,),
    ).fetchone()
    if not row:
        raise HTTPException(409, "原记录已恢复、停用或移除，请刷新列表")
    return row


def _pair(conn, source, target):
    old = _source(conn, source)
    if old["is_project"] or not old["quick_hash"]:
        raise HTTPException(409, "没有可核对的普通文件指纹")
    new = conn.execute(
        f"SELECT {COLUMNS},e.quick_hash,e.file_key,m.scan_error {FROM} AND e.id=? AND {CANDIDATE}",
        (target, old["quick_hash"], old["size"], old["mtime"]),
    ).fetchone()
    if not new or new["scan_error"]:
        raise HTTPException(409, "目标已变化或尚未完成同步，请重新扫描")
    tags = list(
        conn.execute(
            "SELECT et.entry_id,t.id,t.name,t.color,et.source FROM entry_tags et "
            "JOIN tags t ON et.tag_id=t.id WHERE et.entry_id IN (?,?) ORDER BY et.entry_id,t.id",
            (source, target),
        )
    )
    signature = hashlib.sha256(
        json.dumps([tuple(old), tuple(new), list(map(tuple, tags))]).encode()
    ).digest()
    existing = {t[1] for t in tags if t[0] == target}
    add = [
        (t[1], t[2])
        for t in tags
        if t[0] == source and t[4] != "auto" and t[1] not in existing
    ]
    note = old["note"] if not new["note"] else ""
    star = old["starred"] and not new["starred"]
    return (
        new,
        star,
        note,
        add,
        signature,
        bool(old["note"] and new["note"] and old["note"] != new["note"]),
    )


def _verify_target(db, target):
    try:
        entry, path = ensure_entry_safe_path(db, target["id"])
        mount = db.get_mount(entry["mount_id"])
        if (
            not mount
            or not mount["enabled"]
            or path != Path(target["path"])
            or Path(entry["mount_path"]).resolve() != Path(entry["mount_path"])
            or is_index_artifact(path, db.db_path)
            or not path.is_file()
        ):
            raise OSError()
        st = path.stat()
        if (
            (st.st_size, st.st_mtime) != (target["size"], target["mtime"])
            or (target["file_key"] and _file_key(st) != target["file_key"])
            or compute_quick_hash(path, st.st_size) != target["quick_hash"]
        ):
            raise OSError()
        after = path.stat()
        if (st.st_ino, st.st_size, st.st_mtime_ns) != (
            after.st_ino,
            after.st_size,
            after.st_mtime_ns,
        ):
            raise OSError()
    except (OSError, RuntimeError):
        raise HTTPException(
            409, "目标文件不可读或内容已变动，请先同步目标目录"
        ) from None


def router(db, hub):
    api = APIRouter(prefix="/api/missing")
    plans = {}
    lock = threading.Lock()

    @api.get("")
    def missing(
        q: str = Query(default="", max_length=200),
        mount_id: int | None = None,
        marked: bool = False,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=40, ge=1, le=100),
    ):
        where = FROM + " AND e.missing_since IS NOT NULL"
        params = []
        if mount_id is not None:
            where += " AND e.mount_id=?"
            params.append(mount_id)
        if marked:
            where += " AND " + ANNOTATED
        if q.strip():
            where += """ AND (instr(lower(e.rel_path),lower(?)) OR instr(lower(e.note),lower(?))
                OR EXISTS (SELECT 1 FROM entry_tags et JOIN tags t ON et.tag_id=t.id
                WHERE et.entry_id=e.id AND et.source<>'auto' AND instr(lower(t.name),lower(?))))"""
            params.extend([q.strip()] * 3)
        with db.read_snapshot() as conn:
            total = conn.execute("SELECT COUNT(*) " + where, params).fetchone()[0]
            rows = conn.execute(
                f"SELECT {COLUMNS} {where} ORDER BY e.missing_since DESC,e.id DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            )
            return {"items": _items(conn, rows), "total": total}

    @api.get("/{source}/candidates")
    def candidates(source: int, offset: int = Query(default=0, ge=0)):
        with db.read_snapshot() as conn:
            old = _source(conn, source)
            args = (old["quick_hash"], old["size"], old["mtime"])
            where = f"{FROM} AND {CANDIDATE}"
            if old["is_project"] or not old["quick_hash"]:
                return {"items": [], "total": 0}
            total = conn.execute("SELECT COUNT(*) " + where, args).fetchone()[0]
            rows = conn.execute(
                f"""SELECT {COLUMNS} {where} ORDER BY (e.name=?) DESC,
                (e.mount_id=?) DESC,e.mtime DESC,e.id DESC LIMIT 10 OFFSET ?""",
                (*args, old["name"], old["mount_id"], offset),
            )
            return {"items": _items(conn, rows), "total": total}

    @api.post("/{source}/preview")
    def preview(source: int, choice: Choice):
        with db.read_snapshot() as conn:
            new, star, note, tags, sig, conflict = _pair(conn, source, choice.target)
        token = None
        if star or note or tags:
            _verify_target(db, new)
            token = secrets.token_urlsafe(24)
            with lock:
                if len(plans) >= 16:
                    plans.pop(next(iter(plans)))
                plans[token] = (source, choice.target, sig, time.monotonic() + 300)
        return {
            "token": token,
            "path": new["path"],
            "star": bool(star),
            "note": note,
            "tags": [t[1] for t in tags],
            "conflict": conflict,
            "large": new["size"] > 65536,
        }

    @api.post("/{source}/apply")
    def apply(source: int, choice: Choice):
        with lock:
            plan = plans.pop(choice.token, None)
        if (
            not plan
            or plan[:2] != (source, choice.target)
            or time.monotonic() > plan[3]
        ):
            raise HTTPException(409, "预览已失效，请重新选择文件")
        with db.read_snapshot() as conn:
            target = _pair(conn, source, choice.target)[0]
        receipt = {}
        with db.scan_lock(target["mount_id"]):
            _verify_target(db, target)
            with db._batch_write([choice.target], "annotations", receipt) as conn:
                new, star, note, tags, sig, _ = _pair(conn, source, choice.target)
                if sig != plan[2] or dict(target) != dict(new):
                    raise HTTPException(409, "记录已发生变化，请重新预览")
                write_annotations(conn, {choice.target: (new, star, note, [])})
                conn.executemany(
                    "INSERT INTO entry_tags(entry_id,tag_id,source) VALUES(?,?,'manual')",
                    ((choice.target, tid) for tid, _ in tags),
                )
        message = "已将失联档案的整理记录补充到选定文件"
        db.log_activity("missing_annotations", message)
        hub.publish(
            event_type="missing_annotations",
            message=message,
            pending_proposals=db.count_pending_proposals(),
        )
        return {"updated": 1, "target_path": new["path"], **receipt}

    return api
