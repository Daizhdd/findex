"""Portable index annotations. Archive paths are lookup keys, never filesystem inputs."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import threading
import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from starlette.concurrency import run_in_threadpool

from .pinyin import build_search_pinyin

MAX_BYTES = 16 * 1024**2
MAX_ITEMS = 10000
FORMAT = "findex.annotations.v1"


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    stars: bool = True
    notes: bool = True
    tags: bool = True


class Label(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=40, pattern=r"^[^\x00-\x1f]+$")
    color: str = Field(pattern=r"^#[0-9a-fA-F]{6}$")

    @field_validator("name")
    @classmethod
    def clean(cls, name):
        if not name.strip() or name != name.strip():
            raise ValueError("invalid label")
        return name


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    path: str = Field(min_length=1, max_length=32768)
    size: int = Field(ge=0, le=2**63 - 1)
    mtime: float
    fingerprint: str = Field(pattern=r"^(?:[0-9a-f]{64})?$")
    project: str = Field(default="", max_length=100)
    files: int = Field(default=0, ge=0)
    star: bool = False
    note: str = Field(default="", max_length=65536)
    tags: list[Label] = Field(default_factory=list, max_length=500)

    @field_validator("path")
    @classmethod
    def relative(cls, path):
        if any(p in ("", ".", "..") for p in path.split("/")) or re.search(
            r"[:\\\x00]", path
        ):
            raise ValueError("invalid relative path")
        return path


class Archive(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["findex.annotations.v1"]
    created: int = Field(ge=0, le=253402300799)
    items: list[Record] = Field(min_length=1, max_length=MAX_ITEMS)

    @model_validator(mode="after")
    def unique(self):
        if len({r.path for r in self.items}) != len(self.items):
            raise ValueError("duplicate path")
        colors = {}
        for r in self.items:
            for label in r.tags:
                if colors.setdefault(label.name, label.color) != label.color:
                    raise ValueError("conflicting colors")
            if len({t.name for t in r.tags}) != len(r.tags):
                raise ValueError("duplicate label")
        return self


def _mount(conn, mid):
    mount = conn.execute(
        "SELECT * FROM mounts WHERE id=? AND enabled=1", (mid,)
    ).fetchone()
    if not mount:
        raise HTTPException(409, "目录已移除或暂停，请重新选择目录")
    return mount


def _tags(conn, mid, export=False):
    result = {}
    sql = """SELECT e.id,t.name,t.color FROM entries e JOIN entry_tags et ON e.id=et.entry_id
           JOIN tags t ON et.tag_id=t.id WHERE e.mount_id=?"""
    if export:
        sql += " AND et.source <> 'auto'"
    for eid, name, color in conn.execute(sql + " ORDER BY e.id,t.name", (mid,)):
        result.setdefault(eid, []).append({"name": name, "color": color})
    return result


def export_records(db, mid, fields):
    if not any(fields.model_dump().values()):
        raise HTTPException(400, "请至少选择一项记录")
    with db.read_snapshot() as conn:
        _mount(conn, mid)
        labels = _tags(conn, mid, True) if fields.tags else {}
        rows = conn.execute(
            """
            SELECT id,rel_path,size,mtime,quick_hash,is_project,project_type,project_file_count,starred,note
            FROM entries WHERE mount_id=? AND ((? AND starred=1) OR (? AND note<>'') OR
            (? AND EXISTS(SELECT 1 FROM entry_tags t WHERE t.entry_id=entries.id AND t.source<>'auto')))
            ORDER BY rel_path LIMIT ?
        """,
            (mid, fields.stars, fields.notes, fields.tags, MAX_ITEMS + 1),
        )
        items = []
        used = 0
        for row in rows:
            if len(items) >= MAX_ITEMS:
                raise HTTPException(413, "超过 10,000 条记录，请分开导出不同字段")
            item = dict(
                path=row["rel_path"],
                size=row["size"],
                mtime=row["mtime"],
                fingerprint=row["quick_hash"],
                project=row["project_type"] if row["is_project"] else "",
                files=row["project_file_count"],
                star=fields.stars and bool(row["starred"]),
                note=row["note"] if fields.notes else "",
                tags=labels.get(row["id"], []),
            )
            used += len(
                json.dumps(item, ensure_ascii=False, separators=(",", ":")).encode()
            )
            if used > MAX_BYTES:
                raise HTTPException(413, "整理记录超过 16 MiB，请分开导出不同字段")
            items.append(item)
    if not items:
        raise HTTPException(400, "所选字段还没有可导出的记录")
    try:
        data = (
            Archive(format=FORMAT, created=int(time.time()), items=items)
            .model_dump_json()
            .encode()
        )
    except ValidationError:
        raise HTTPException(
            400, "部分记录超长或格式不受支持，请分开导出字段并检查标签与备注"
        ) from None
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "整理记录超过 16 MiB，请分开导出不同字段")
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=findex.findexpack",
            "X-Findex-Count": str(len(items)),
        },
    )


def _matches(item, row):
    if item.size != row["size"] or bool(item.project) != bool(row["is_project"]):
        return False
    if item.project:
        return (
            item.project == row["project_type"]
            and item.files == row["project_file_count"]
            and item.mtime == row["mtime"]
        )
    if not item.size:
        return item.mtime == row["mtime"]
    return bool(item.fingerprint and item.fingerprint == row["quick_hash"]) and (
        item.size <= 65536 or item.mtime == row["mtime"]
    )


def _plan(conn, mid, archive, raw):
    mount = _mount(conn, mid)
    if mount["scan_error"] or mount["last_scanned_at"] is None:
        raise HTTPException(409, "目标目录尚未完整同步，请先重新扫描")
    rows = {
        r["rel_path"]: r
        for r in conn.execute(
            "SELECT * FROM active_entries WHERE mount_id=? AND rel_path IN (SELECT value FROM json_each(?))",
            (mid, json.dumps([i.path for i in archive.items], ensure_ascii=False)),
        )
    }
    labels = _tags(conn, mid)
    colors = dict(conn.execute("SELECT name,color FROM tags"))
    changes = {}
    stats = dict(
        total=len(archive.items),
        missing=0,
        changed=0,
        unchanged=0,
        conflicts=0,
        stars=0,
        notes=0,
        tags=0,
        projects=0,
    )
    examples = {"ready": [], "skipped": [], "conflict": [], "unchanged": []}
    digest = hashlib.sha256(raw)
    digest.update(json.dumps([mid, mount["path"]]).encode())

    def sample(item, status, detail):
        if len(examples[status]) < 60:
            examples[status].append(
                {"path": item.path, "status": status, "detail": detail}
            )

    for item in archive.items:
        row = rows.get(item.path)
        if not row:
            stats["missing"] += 1
            sample(item, "skipped", "未找到对应相对路径")
            continue
        if not _matches(item, row):
            stats["changed"] += 1
            sample(item, "skipped", "文件特征不一致")
            continue
        eid = row["id"]
        existing = {t["name"] for t in labels.get(eid, [])}
        add = [t for t in item.tags if t.name not in existing]
        star = item.star and not row["starred"]
        note = item.note if not row["note"] else ""
        conflict = bool(item.note and row["note"] and item.note != row["note"])
        digest.update(
            json.dumps(
                [
                    eid,
                    row["file_key"],
                    row["mtime"],
                    row["starred"],
                    row["note"],
                    labels.get(eid, []),
                    [colors.get(t.name) for t in add],
                ]
            ).encode()
        )
        details = []
        if conflict:
            stats["conflicts"] += 1
            details.append("保留本机备注")
        if not (star or note or add):
            stats["unchanged"] += 1
            if conflict:
                sample(item, "conflict", "保留本机备注")
            else:
                sample(item, "unchanged", "目标已有相同记录")
            continue
        if star:
            stats["stars"] += 1
            details.append("加星标")
        if note:
            stats["notes"] += 1
            details.append(
                "补备注「" + note[:80] + ("…" if len(note) > 80 else "") + "」"
            )
        if add:
            stats["tags"] += len(add)
            details.append("追加 " + "、".join(t.name for t in add)[:200])
        if item.project:
            stats["projects"] += 1
        sample(item, "conflict" if conflict else "ready", " · ".join(details))
        changes[eid] = (row, star, note, add)
    stats["ready"] = len(changes)
    digest.update(json.dumps(stats).encode())
    return (
        {
            **stats,
            "examples": [r for group in examples.values() for r in group],
            "created": archive.created,
        },
        changes,
        digest.digest(),
    )


def write_annotations(conn, changes):
    """Apply pre-validated, additive fields in the caller's undo transaction."""
    now = time.time()
    for eid, (row, star, note, tags) in changes.items():
        if star:
            conn.execute("UPDATE entries SET starred=1 WHERE id=?", (eid,))
        if note:
            py = build_search_pinyin(row["name"], row["rel_path"], note)
            conn.execute(
                "UPDATE entries SET note=?,pinyin_full=?,pinyin_abbr=? WHERE id=?",
                (note, *py, eid),
            )
        for tag in tags:
            conn.execute(
                "INSERT OR IGNORE INTO tags(name,color,created_at) VALUES(?,?,?)",
                (tag.name, tag.color, now),
            )
            conn.execute(
                "INSERT OR IGNORE INTO entry_tags(entry_id,tag_id,source) SELECT ?,id,'manual' FROM tags WHERE name=?",
                (eid, tag.name),
            )


def router(db, hub):
    api = APIRouter(prefix="/api/mounts/{mid}/annotations")
    plans = {}
    lock = threading.Lock()

    @api.post("/export")
    def export(mid: int, fields: Fields):
        return export_records(db, mid, fields)

    def process(mid, raw, token, fields):
        try:
            archive = Archive.model_validate_json(raw)
        except (ValueError, UnicodeError):
            raise HTTPException(
                400, "整理记录包格式无效、版本不支持或存在重复路径"
            ) from None
        if not any(fields.model_dump().values()):
            raise HTTPException(400, "请至少选择一项记录")
        for item in archive.items:
            if not fields.stars:
                item.star = False
            if not fields.notes:
                item.note = ""
            if not fields.tags:
                item.tags = []
        if token is None:
            with db.read_snapshot() as conn:
                summary, changes, signature = _plan(conn, mid, archive, raw)
            key = None
            if changes:
                key = secrets.token_urlsafe(24)
                with lock:
                    if len(plans) >= 8:
                        plans.pop(next(iter(plans)))
                    # No archive contents persist in the preview cache.
                    plans[key] = (
                        mid,
                        time.monotonic() + 300,
                        signature,
                        list(changes),
                        fields,
                    )
            return {**summary, "token": key}
        with lock:
            preview = plans.pop(token, None)
        if (
            not preview
            or preview[0] != mid
            or preview[1] < time.monotonic()
            or preview[4] != fields
        ):
            raise HTTPException(409, "预览已过期，请重新核对")
        receipt = {}
        with (
            db.scan_lock(mid),
            db._batch_write(preview[3], "annotations", receipt) as conn,
        ):
            summary, changes, signature = _plan(conn, mid, archive, raw)
            if signature != preview[2] or list(changes) != preview[3]:
                raise HTTPException(409, "整理记录包或目标档案已变化，请重新预览")
            write_annotations(conn, changes)
        message = f"已恢复 {len(changes)} 项整理记录"
        db.log_activity("annotations_restored", message)
        hub.publish(
            event_type="annotations_restored",
            message=message,
            pending_proposals=db.count_pending_proposals(),
        )
        return {"updated": len(changes), **receipt}

    @api.post("/{action}")
    async def restore(
        mid: int,
        action: Literal["preview", "apply"],
        request: Request,
        stars: bool = True,
        notes: bool = True,
        tags: bool = True,
    ):
        raw = bytearray()
        async for chunk in request.stream():
            if len(raw) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "仅支持 16 MiB 以内的整理记录包")
            raw.extend(chunk)
        token = (
            request.headers.get("x-findex-preview", "") if action == "apply" else None
        )
        return await run_in_threadpool(
            process, mid, bytes(raw), token, Fields(stars=stars, notes=notes, tags=tags)
        )

    return api
