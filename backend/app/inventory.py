"""Download a filtered inventory without reading or copying the source files."""

from __future__ import annotations

import csv
import io
import unicodedata
from datetime import datetime

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field

from .models import EntrySearch

MAX_ROWS = 100_000
MAX_BYTES = 64 * 1024**2


class InventoryRequest(BaseModel):
    scope: EntrySearch
    expected: int = Field(ge=1, le=MAX_ROWS)
    selected: list[int] | None = Field(default=None, min_length=1, max_length=5000)
    absolute: bool = False
    notes: bool = False
    summaries: bool = False


def safe_cell(value):
    if not isinstance(value, str):
        return value
    # Quoting a CSV field alone does not prevent spreadsheet formula interpretation.
    for ch in unicodedata.normalize("NFKC", value):
        if ch.isspace() or unicodedata.category(ch) in ("Cf", "Cc"):
            continue
        if ch in "=+-@":
            return "'" + value
        break
    return "'" + value if value.startswith(("\t", "\r", "\n")) else value


def local_time(seconds):
    try:
        return datetime.fromtimestamp(seconds).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, ValueError, OSError):
        return ""


class Inventory:
    def __init__(self, options):
        self.options = options
        self.output = io.BytesIO()
        self.stream = io.TextIOWrapper(
            self.output, encoding="utf-8-sig", newline="", write_through=True
        )
        self.writer = csv.writer(self.stream, quoting=csv.QUOTE_ALL)
        header = [
            "文件名",
            "目录",
            "相对路径",
            "类型",
            "扩展名",
            "大小（字节）",
            "修改时间",
            "星标",
            "标签",
        ]
        if options.absolute:
            header.append("完整路径")
        if options.notes:
            header.append("手工备注")
        if options.summaries:
            header.append("智能摘要")
        self.writer.writerow(header)

    def write(self, items):
        for item in items:
            row = [
                item["name"],
                item["mount_name"],
                item["rel_path"],
                "折叠工程" if item["is_project"] else "文件",
                item["ext"],
                item["size"],
                local_time(item["mtime"]),
                "是" if item["starred"] else "否",
                "、".join(t["name"] for t in item["tags"]),
            ]
            if self.options.absolute:
                row.append(item["path"])
            if self.options.notes:
                row.append(item["note"])
            if self.options.summaries:
                row.append(item["ai_summary"])
            self.writer.writerow(map(safe_cell, row))
            if self.output.tell() > MAX_BYTES:
                raise HTTPException(
                    413, "清单超过 64 MiB，请缩小筛选范围或减少导出字段"
                )


def router(db):
    api = APIRouter()

    @api.post("/api/entries/inventory")
    def export(body: InventoryRequest):
        scope = body.scope
        col = (
            db.get_collection(scope.collection_id)
            if scope.collection_id is not None
            else None
        )
        if scope.collection_id is not None and not col:
            raise HTTPException(404, "原合集已移除")
        report = Inventory(body)
        try:
            _, total = db.query_entries(
                **scope.model_dump(exclude={"limit", "offset", "collection_id"}),
                rules=col["rules"] if col else None,
                selected_ids=body.selected,
                limit=body.expected,
                inventory=report,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        if total != body.expected:
            raise HTTPException(409, "档案数量已变化，请刷新后重新导出")
        return Response(
            content=report.output.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": "attachment; filename=findex-inventory.csv",
                "Cache-Control": "no-store",
            },
        )

    return api
