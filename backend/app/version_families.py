"""Version suggestions from the index, bounded read-only comparison and additive marks."""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .actions import ensure_entry_safe_path
from .annotation_transfer import Label, write_annotations
from .config import TEXT_PREVIEW_EXTS
from .office_preview import office_preview
from .scanner import is_index_artifact
from .text_preview import preview_text

_EDGE = " ._-–—·()[]【】"
_DATE = r"(?:19|20)\d\d[-_.]?(?:0[1-9]|1[0-2])[-_.]?(?:0[1-9]|[12]\d|3[01])"
_PREFIX = re.compile(rf"^{_DATE}(?!\d)")
_DECORATION = (
    rf"(?<!\d){_DATE}|"
    r"(?:v|rev|(?<![a-z])r)\s*\d+(?:\.\d+)*|第\s*[一二三四五六七八九十百\d]+\s*[版稿]|版\s*\d+|"
    r"初稿|草稿|修订版?|修改版?|定稿|终稿|最终版?|终极版|确认版|审核版|备份|副本|"
    r"(?<![a-z])(?:draft|wip|rev|revised|final|latest|copy|backup|bak|old|new)|"
    r"\(\s*\d+\s*\)"
)
_TRAILING = re.compile(rf"(?:{_DECORATION})$")
_GENERIC = re.compile(
    r"(?:img|dsc[nf]?|pxl|pic|picture|photo|image|screenshot|screenrecording|vid|mov|"
    r"微信图片|微信截图|屏幕截图|屏幕快照|截图|新建文本文档|新建文件夹|untitled|newtextdocument)"
    r"(?:\d.*)?$"
)


def normalize_family_stem(stem: str) -> str:
    """Accept the filename stem (extension already removed). Empty means unsafe to group."""
    value = unicodedata.normalize("NFKC", stem).casefold().strip()
    while value:
        # Retain parentheses until numbered copies have been recognized.
        previous = value
        value = _PREFIX.sub("", value.strip(" ._-–—·"))
        value = _TRAILING.sub("", value).strip(" ._-–—·")
        if value == previous:
            if value.endswith((")", "]", "】")):
                inner = value.rstrip(")]】").rstrip()
                if _TRAILING.search(inner):
                    value = _TRAILING.sub("", inner).rstrip(_EDGE)
                    continue
            break
    value = re.sub(r"[\s_.–—-]+", " ", value.strip(_EDGE))
    compact = "".join(ch for ch in value if ch.isalnum())
    if (not compact or compact.isnumeric() or (len(compact) == 1 and compact.isascii())
            or _GENERIC.fullmatch(compact)):
        return ""
    return value


def _key(row):
    ext = row["ext"]
    stem = row["name"][:-len(ext)] if ext else row["name"]
    return normalize_family_stem(stem), ext.casefold()


_ACTIVE = """FROM entries e JOIN mounts m ON m.id=e.mount_id
             WHERE m.enabled=1 AND e.missing_since IS NULL AND e.is_project=0"""


def _members(db, conn, ids):
    members = []
    for start in range(0, len(ids), 500):
        chunk = ids[start:start + 500]
        slots = ",".join("?" for _ in chunk)
        rows = conn.execute(f"""SELECT e.id,e.mount_id,m.name AS mount_name,m.path AS mount_path,
            e.path,e.rel_path,e.name,e.ext,e.size,e.mtime,e.category,e.is_project,e.starred,e.note
            {_ACTIVE} AND e.id IN ({slots})""", chunk)
        members.extend(dict(r) for r in rows)
    if len(members) != len(ids):
        raise HTTPException(404, "档案已失联、不是单文件或所在目录已停用，请刷新后重试")
    db._attach_tags(conn, members)
    for item in members:
        item.pop("ai_summary", None)
    return {item["id"]: item for item in members}


def list_families(db, *, mount_id=None, category=None, q="", sort="bytes", limit=12, offset=0,
                  compact=False):
    filters, params = "", []
    if mount_id is not None:
        filters += " AND e.mount_id=?"
        params.append(mount_id)
    if category:
        filters += " AND e.category=?"
        params.append(category)
    needle = q.strip().casefold().replace("\\", "/")
    paths = ",e.path,e.rel_path,m.name AS mount_name" if needle else ""
    with db.read_snapshot() as conn:
        groups = defaultdict(list)
        for row in conn.execute(f"""SELECT e.id,e.name,e.ext,e.mtime,e.size,e.quick_hash{paths}
                                   {_ACTIVE}{filters}""", params):
            key = _key(row)
            if key[0]:
                groups[key].append(row)
        families = []
        for (stem, ext), rows in groups.items():
            if len(rows) < 2:
                continue
            if needle and needle not in stem and not any(
                needle in r[k].casefold().replace("\\", "/")
                for r in rows for k in ("name", "rel_path", "path", "mount_name")
            ):
                continue
            if len({(r["name"], r["size"], r["mtime"], r["quick_hash"]) for r in rows}) == 1:
                continue
            rows.sort(key=lambda r: (r["mtime"], r["size"], r["id"]), reverse=True)
            families.append({"stem": stem, "ext": ext, "count": len(rows),
                             "history_bytes": sum(r["size"] for r in rows[1:]),
                             "latest_mtime": rows[0]["mtime"], "latest_id": rows[0]["id"],
                             "members": rows[:8] if compact else rows})
        by = {"bytes": "history_bytes", "count": "count", "latest": "latest_mtime"}[sort]
        families.sort(key=lambda f: (-f[by], f["stem"], f["ext"]))
        page = families[offset:offset + limit]
        members = _members(db, conn, [r["id"] for f in page for r in f["members"]])
        for family in page:
            rows = family["members"]
            latest = rows[0]
            timeline = []
            for row in rows:
                item = members[row["id"]]
                for field in ("mount_path", "path", "is_project"):
                    item.pop(field)
                if compact:
                    item.pop("note")
                    item.pop("tags")
                item["is_latest"] = row["id"] == latest["id"]
                item["same_fingerprint_as_latest"] = (
                    row["size"] == latest["size"] and bool(row["quick_hash"])
                    and row["quick_hash"] == latest["quick_hash"]
                )
                timeline.append(item)
            family["members"] = timeline
        return {"total": len(families), "total_files": sum(f["count"] for f in families),
                "history_bytes": sum(f["history_bytes"] for f in families),
                "items": page, "limit": limit, "offset": offset}


MAX_LINES = 400


def _extract(path):
    ext = path.suffix.lower()
    if ext in TEXT_PREVIEW_EXTS or not ext:
        preview = preview_text(path)
        if preview["kind"] != "text":
            return None
        text = preview["content"]
    elif ext in (".docx", ".xlsx", ".pptx"):
        preview = office_preview(path)
        if preview["kind"] != "office":
            return None
        chunks = []
        for page in preview["pages"]:
            if ext != ".docx":
                chunks.append(page["title"])
            for block in page["blocks"]:
                if "text" in block:
                    chunks.append(block["text"])
                else:
                    chunks.extend("\t".join(row) for row in block["rows"])
        text = "\n".join(chunks)
    else:
        return None
    lines = text.splitlines()
    return lines[:MAX_LINES], preview["truncated"] or len(lines) > MAX_LINES


def compare(db, left_id, right_id):
    if left_id == right_id:
        raise HTTPException(422, "请选择两个不同版本")
    with db.read_snapshot() as conn:
        entries = _members(db, conn, [left_id, right_id])
    left, right = entries[left_id], entries[right_id]
    paths = []
    try:
        for entry in (left, right):
            _, path = ensure_entry_safe_path(db, entry["id"], indexed_entry=entry)
            if is_index_artifact(path, db.db_path):
                raise PermissionError
            if not path.is_file():
                raise FileNotFoundError
            info = path.stat()
            if (info.st_size, info.st_mtime) != (entry["size"], entry["mtime"]):
                raise HTTPException(409, "文件已变化，请同步目录后再对比")
            paths.append(path)
        a, b = map(_extract, paths)
    except PermissionError as exc:
        raise HTTPException(403, "无法访问该路径或路径已超出挂载目录") from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(404, "文件已失联或不可读，请重新同步目录") from exc
    result = {"left": left, "right": right, "size_delta": right["size"] - left["size"],
              "mtime_delta": right["mtime"] - left["mtime"], "lines": [],
              "insertions": 0, "deletions": 0, "truncated": False}
    if a is None or b is None:
        return {**result, "kind": "metadata", "reason": "一侧为二进制或无法提取可读正文，仅对比档案信息。"}
    result.update(kind="text", truncated=a[1] or b[1])
    for op, i, end_i, j, end_j in SequenceMatcher(None, a[0], b[0], autojunk=False).get_opcodes():
        for k in range(i, end_i):
            result["lines"].append({"kind": "equal" if op == "equal" else "delete",
                                    "left_line": k + 1, "right_line": j + k - i + 1 if op == "equal" else None,
                                    "text": a[0][k]})
        if op != "equal":
            result["deletions"] += end_i - i
            result["insertions"] += end_j - j
            for k in range(j, end_j):
                result["lines"].append({"kind": "insert", "left_line": None,
                                        "right_line": k + 1, "text": b[0][k]})
    return result


Id = Annotated[int, Field(gt=0, le=2**63 - 1)]
TagName = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[^\x00-\x1f]+$")]


class ExpectedMember(BaseModel, extra="forbid", strict=True, allow_inf_nan=False):
    id: Id
    mtime: float
    size: int


class Mark(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    latest_id: Id
    archive_ids: list[Id] = Field(max_length=4999)
    expected: list[ExpectedMember] | None = Field(default=None, max_length=5000)
    star_latest: bool = True
    latest_tag: TagName | None = "当前版本"
    archive_tag: TagName | None = "历史版本"

    @model_validator(mode="after")
    def validate_selection(self):
        if len(set([self.latest_id, *self.archive_ids])) != len(self.archive_ids) + 1:
            raise ValueError("归档条目不可重复或包含最新版")
        if not (self.star_latest or self.latest_tag or (self.archive_ids and self.archive_tag)):
            raise ValueError("请至少选择一项标记")
        if self.latest_tag and self.latest_tag == self.archive_tag:
            raise ValueError("当前与历史版本请使用不同标签")
        return self


def router(db, hub):
    api = APIRouter(prefix="/api/version-families")

    @api.get("")
    def families(mount_id: Id | None = None, category: str | None = None,
                 q: str = Query("", max_length=1024), sort: Literal["bytes", "count", "latest"] = "bytes",
                 limit: int = Query(12, ge=1, le=100), offset: int = Query(0, ge=0)):
        return list_families(db, mount_id=mount_id, category=category, q=q, sort=sort, limit=limit, offset=offset)

    @api.get("/diff")
    def diff(left_id: Id, right_id: Id):
        return compare(db, left_id, right_id)

    @api.post("/mark")
    def mark(body: Mark):
        changes = {}
        receipt = {}

        def select(conn):
            members = _members(db, conn, [body.latest_id, *body.archive_ids])
            key = _key(members[body.latest_id])
            if not key[0] or any(_key(item) != key for item in members.values()):
                raise HTTPException(409, "所选档案不属于同一版本家族，请刷新")
            if body.expected is not None and (
                {(v.id, v.mtime, v.size) for v in body.expected}
                != {(v["id"], v["mtime"], v["size"]) for v in members.values()}
            ):
                raise HTTPException(409, "档案版本已变化，请刷新并重新选择")
            for eid, item in members.items():
                latest = eid == body.latest_id
                star = latest and body.star_latest and not item["starred"]
                name = body.latest_tag if latest else body.archive_tag
                tags = []
                if name and not any(t["name"] == name for t in item["tags"]):
                    tags.append(Label(name=name, color="#247769" if latest else "#86643C"))
                if star or tags:
                    changes[eid] = (item, star, "", tags)
            return list(changes)

        with db._batch_write(select, "annotations", receipt) as conn:
            write_annotations(conn, changes)
        if receipt["changed"]:
            message = f"已标记 {receipt['changed']} 份版本档案"
            db.log_activity("version_mark", message)
            hub.publish(event_type="version_mark", message=message, refresh_entries=True,
                        pending_proposals=db.count_pending_proposals(),
                        undo_token=receipt["undo_token"], undo_seconds=receipt["undo_seconds"])
        return {**receipt, "updated": receipt["changed"]}

    return api
