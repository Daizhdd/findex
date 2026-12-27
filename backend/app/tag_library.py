"""Atomic tag maintenance with an impact preview and a guarded, short-lived undo."""

from __future__ import annotations

import hashlib
import json
import secrets
import time
import threading
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from .classifier import AUTOMATIC_NAMES


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: Literal["edit", "merge", "delete"]
    name: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = Field(default=None, pattern=r"^#[a-fA-F0-9]{6}$")
    target: int | None = Field(default=None, gt=0)
    revision: str | None = None


class Undo(BaseModel):
    token: str


def _snapshot(conn, ids, names):
    """Limit conflict detection to affected tags, rules, saved scopes and file identities."""
    args = (json.dumps(ids),)
    tags = list(
        map(
            tuple,
            conn.execute(
                "SELECT id,name,color,created_at FROM tags WHERE id IN (SELECT value FROM json_each(?)) "
                "OR name IN (SELECT value FROM json_each(?)) ORDER BY id",
                (*args, json.dumps(names)),
            ),
        )
    )
    links = list(
        map(
            tuple,
            conn.execute(
                "SELECT tag_id,entry_id,source,e.file_key,e.size,e.mtime,e.quick_hash FROM entry_tags "
                "JOIN entries e ON e.id=entry_id WHERE tag_id IN (SELECT value FROM json_each(?)) "
                "ORDER BY tag_id,entry_id",
                args,
            ),
        )
    )
    routes = list(
        map(
            tuple,
            conn.execute(
                "SELECT original,tag_id FROM auto_tag_routes WHERE tag_id IN (SELECT value FROM json_each(?)) "
                "OR original IN (SELECT value FROM json_each(?)) ORDER BY original",
                (*args, json.dumps(names)),
            ),
        )
    )
    rules = [
        (r["id"], r["name"], r["rules_json"])
        for r in conn.execute(
            "SELECT id,name,rules_json FROM smart_collections ORDER BY id"
        )
        if set(json.loads(r["rules_json"]).get("tag_names", [])) & set(names)
    ]
    saved = [
        (r["id"], r["name"], r["params"])
        for r in conn.execute("SELECT id,name,params FROM saved_searches ORDER BY id")
        if json.loads(r["params"]).get("tag_id") in ids
    ]
    custom = list(map(tuple, conn.execute(
        "SELECT id,tag_id,name,enabled,rules_json,updated_at FROM auto_tag_rules "
        "WHERE tag_id IN (SELECT value FROM json_each(?)) ORDER BY id", args,
    )))
    return tags, links, routes, rules, saved, custom


def _digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def _plan(conn, source, body):
    def get(tag_id):
        row = conn.execute("SELECT * FROM tags WHERE id=?", (tag_id,)).fetchone()
        if not row:
            raise HTTPException(409, "标签已不存在，请刷新后重试")
        return row

    old = get(source)
    dest = get(body.target) if body.action == "merge" else old
    name = body.name if body.action == "edit" else dest["name"]
    if body.action == "edit":
        if not name or not body.color or any(ord(ch) < 32 for ch in name):
            raise HTTPException(400, "请填写名称和颜色")
        if conn.execute(
            "SELECT id FROM tags WHERE name=? AND id<>?", (name, source)
        ).fetchone():
            raise HTTPException(409, "已有同名标签，如需合并，请选择「合并」")
    if body.action == "merge" and source == dest["id"]:
        raise HTTPException(400, "请选择另一个标签")
    ids = sorted({source, dest["id"]})
    names = sorted({old["name"], name})
    state = _snapshot(conn, ids, names)
    _, links, routes, rules, saved, custom = state
    auto_rules = [title for _, tid, title, *_ in custom if tid == source]
    if body.action == "delete" and auto_rules:
        raise HTTPException(409, f"此标签被 {len(auto_rules)} 条自定义自动规则引用，请先更换目标标签或合并。")
    linked = {eid for tid, eid, *_ in links if tid == source}
    overlap = {eid for tid, eid, *_ in links if tid != source} & linked
    collections = [
        title for _, title, raw in rules if old["name"] in json.loads(raw)["tag_names"]
    ]
    searches = [title for _, title, raw in saved if json.loads(raw)["tag_id"] == source]
    if body.action == "delete" and (linked or collections or searches or routes):
        raise HTTPException(
            409, "此标签仍有关联、合集、常用搜索或自动规则。可将其合并到另一个标签。"
        )
    plan = {
        "old": old["name"],
        "name": name,
        "affected": len(linked),
        "overlap": len(overlap),
        "collections": collections,
        "auto_rules": auto_rules,
        "auto_rule_count": len(auto_rules),
        "searches": searches,
        "destination": dest["id"],
        "revision": _digest([source, body.model_dump(exclude={"revision"}), state]),
    }
    return plan, ids, names, state


def _apply(conn, source, body, plan, state):
    old, name, dest = plan["old"], plan["name"], plan["destination"]
    _, _, _, rules, saved, _ = state
    if body.action == "delete":
        conn.execute("DELETE FROM tags WHERE id=?", (source,))
        return
    if body.action == "edit":
        conn.execute(
            "UPDATE tags SET name=?,color=? WHERE id=?", (name, body.color, source)
        )
    else:
        # A manual assignment must survive even if the target was originally AI-generated.
        conn.execute(
            """
            INSERT INTO entry_tags(entry_id,tag_id,source)
            SELECT entry_id,?,source FROM entry_tags WHERE tag_id=?
            ON CONFLICT(entry_id,tag_id) DO UPDATE SET source=excluded.source
            WHERE excluded.source='manual' OR
                  (entry_tags.source LIKE 'ai:%' AND excluded.source NOT LIKE 'ai:%')
        """,
            (dest, source),
        )
        conn.execute(
            "UPDATE auto_tag_routes SET tag_id=? WHERE tag_id=?", (dest, source)
        )
        conn.execute(
            "UPDATE auto_tag_rules SET tag_id=?,updated_at=? WHERE tag_id=?", (dest, time.time(), source)
        )
        for sid, _, raw in saved:
            params = json.loads(raw)
            if params.get("tag_id") == source:
                params["tag_id"] = dest
                conn.execute(
                    "UPDATE saved_searches SET params=? WHERE id=?",
                    (json.dumps(params), sid),
                )
        conn.execute("DELETE FROM tags WHERE id=?", (source,))
    if old != name:
        # Route future scanner suggestions by the built-in rule name, including chained merges.
        if old in AUTOMATIC_NAMES:
            conn.execute(
                "INSERT OR IGNORE INTO auto_tag_routes VALUES(?,?)", (old, dest)
            )
        for cid, _, raw in rules:
            rule = json.loads(raw)
            if old in rule["tag_names"]:
                rule["tag_names"] = list(
                    dict.fromkeys(name if n == old else n for n in rule["tag_names"])
                )
                conn.execute(
                    "UPDATE smart_collections SET rules_json=? WHERE id=?",
                    (json.dumps(rule), cid),
                )


def _restore(conn, ids, before):
    tags, links, routes, rules, saved, custom = before
    # Restore only the two tag IDs covered by the verified post-edit state.
    for tid, name, color, created in tags:
        conn.execute(
            "INSERT INTO tags(id,name,color,created_at) VALUES(?,?,?,?) ON CONFLICT(id) "
            "DO UPDATE SET name=excluded.name,color=excluded.color",
            (tid, name, color, created),
        )
    conn.executemany(
        "UPDATE auto_tag_rules SET tag_id=?,updated_at=? WHERE id=?",
        ((tid, updated, rid) for rid, tid, _, _, _, updated in custom),
    )
    for tid in ids:
        conn.execute("DELETE FROM entry_tags WHERE tag_id=?", (tid,))
        conn.execute("DELETE FROM auto_tag_routes WHERE tag_id=?", (tid,))
    conn.executemany(
        "INSERT INTO entry_tags(tag_id,entry_id,source) VALUES(?,?,?)",
        (r[:3] for r in links),
    )
    conn.executemany("INSERT OR IGNORE INTO auto_tag_routes VALUES(?,?)", routes)
    conn.executemany(
        "UPDATE smart_collections SET rules_json=? WHERE id=?",
        ((raw, i) for i, _, raw in rules),
    )
    conn.executemany(
        "UPDATE saved_searches SET params=? WHERE id=?",
        ((raw, i) for i, _, raw in saved),
    )


def router(db, hub):
    api = APIRouter(prefix="/api/tags")
    lock = threading.Lock()
    undo = None
    cleanup = None

    def expire(token):
        nonlocal undo
        with lock:
            if undo and undo[0] == token:
                undo = None

    @api.delete("/{source}")
    def remove_unused(source: int):
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM tags WHERE id=?", (source,)).fetchone():
                raise HTTPException(404, "标签不存在")
            _plan(conn, source, Edit(action="delete"))
            conn.execute("DELETE FROM tags WHERE id=?", (source,))
        return {"ok": True}

    @api.post("/{source}/preview")
    def preview(source: int, body: Edit):
        with db.read_snapshot() as conn:
            return _plan(conn, source, body)[0]

    @api.post("/{source}/apply")
    def apply(source: int, body: Edit):
        nonlocal undo, cleanup
        with lock:
            with db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                plan, ids, names, state = _plan(conn, source, body)
                if body.revision != plan["revision"]:
                    raise HTTPException(409, "标签关联或相关规则已变化，请重新预览")
                _apply(conn, source, body, plan, state)
                expected = _digest(_snapshot(conn, ids, names))
            token = secrets.token_urlsafe(24)
            undo = (token, time.monotonic() + 60, ids, names, state, expected)
            if cleanup:
                cleanup.cancel()
            cleanup = threading.Timer(60, expire, args=(token,))
            cleanup.daemon = True
            cleanup.start()
        hub.publish(
            event_type="tag_library",
            message="已更新标签库",
            pending_proposals=db.count_pending_proposals(),
        )
        return {
            "token": token,
            "destination": plan["destination"] if body.action != "delete" else None,
        }

    @api.post("/undo")
    def revert(body: Undo):
        nonlocal undo
        with lock:
            if not undo or undo[0] != body.token or undo[1] < time.monotonic():
                raise HTTPException(409, "撤销已过期或被新操作替换")
            _, _, ids, names, state, expected = undo
            with db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                if _digest(_snapshot(conn, ids, names)) != expected:
                    raise HTTPException(409, "后续操作已改变相关记录，已保留新内容")
                _restore(conn, ids, state)
            undo = None
        hub.publish(
            event_type="tag_library",
            message="标签变更已撤销",
            pending_proposals=db.count_pending_proposals(),
        )
        return {"ok": True}

    return api
