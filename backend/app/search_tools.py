"""HTTP endpoints for user-created searches, local document indexing, and selection snapshots."""
import json
import sqlite3
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .content_search import parse
from .models import EntrySearch, BatchNotesRequest


class SavedSearch(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    params: EntrySearch


class NoteEdit(BatchNotesRequest):
    revision: str | None = None


def router(db, documents):
    api = APIRouter(prefix="/api")

    @api.get("/search/saved")
    def list_saved():
        with db.read_snapshot() as conn:
            return [{"id": r["id"], "name": r["name"], "params": json.loads(r["params"])}
                    for r in conn.execute("SELECT * FROM saved_searches ORDER BY id DESC")]

    @api.post("/search/saved")
    def save(body: SavedSearch):
        name = body.name.strip()
        if not name or len(body.params.q) > 2048:
            raise HTTPException(400, "名称不能为空，搜索词最多 2,048 个字符")
        try:
            parse(body.params.q.strip())
            exclude = {"limit", "offset"}
            if body.params.mount_id is None:
                exclude.update({"folder", "folder_recursive"})
            params = body.params.model_dump_json(exclude_none=True, exclude=exclude)
            with db.connect() as conn:
                cur = conn.execute("INSERT INTO saved_searches(name,params,created) VALUES(?,?,?)",
                                   (name, params, time.time()))
                return {"id": cur.lastrowid}
        except sqlite3.IntegrityError:
            raise HTTPException(409, "已有同名搜索，请换个名字") from None
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None

    @api.delete("/search/saved/{saved_id}")
    def remove(saved_id: int):
        with db.connect() as conn:
            conn.execute("DELETE FROM saved_searches WHERE id=?", (saved_id,))
        return {"ok": True}

    @api.get("/search/documents")
    def document_status():
        return documents.status()

    @api.post("/search/documents/cancel")
    def cancel():
        return documents.cancel()

    @api.post("/search/documents/{mid}")
    def index(mid: int, retry: bool = False):
        return documents.start(mid, retry)

    @api.delete("/search/documents/{mid}")
    def clear(mid: int):
        return documents.clear(mid)

    @api.post("/entries/selection")
    def select(params: EntrySearch):
        col = db.get_collection(params.collection_id) if params.collection_id is not None else None
        if params.collection_id is not None and not col:
            raise HTTPException(404, "智能合集已移除")
        try:
            items, total = db.query_entries(
                **params.model_dump(exclude={"limit", "offset", "collection_id"}),
                rules=col["rules"] if col else None, limit=5000, selection_only=True,
            )
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        if total > 5000:
            raise HTTPException(400, f"共 {total:,} 条结果，跨页选择上限为 5,000 项，请缩小范围")
        return {"items": items, "total": total}

    @api.post("/entries/batch/notes/preview")
    def preview(body: NoteEdit):
        with db.read_snapshot() as conn:
            return db.note_plan(conn, body.entry_ids, body.note, body.mode)

    @api.post("/entries/batch/notes")
    def notes(body: NoteEdit):
        if not body.revision:
            raise HTTPException(409, "请先预览备注变更")
        receipt = {}
        try:
            updated = db.batch_update_notes(body.entry_ids, body.note, body.mode, receipt=receipt,
                                            revision=body.revision)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from None
        documents.hub.publish(event_type="batch_note", message=f"已批量修改 {receipt['changed']} 项备注",
                              pending_proposals=db.count_pending_proposals())
        return {"updated": updated, **receipt}

    return api
