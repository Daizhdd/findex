"""Local, additive tag rules. All matching uses indexed metadata only."""
from __future__ import annotations

import hashlib
import json
import time
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import CATEGORY_META
from .folder_browser import normalize_folder
from .models import CollectionName, _extensions

Id = Annotated[int, Field(gt=0, le=2**63 - 1)]
Size = Annotated[int, Field(ge=0, le=2**53 - 1)]


class Conditions(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mount_id: Id | None = None
    folder: str = ""
    folder_recursive: bool = True
    categories: list[str] = Field(default_factory=list, max_length=64)
    exts: list[str] = Field(default_factory=list)
    name_contains: str = Field(default="", max_length=255)
    path_contains: str = Field(default="", max_length=1024)
    min_size: Size | None = None
    max_size: Size | None = None
    is_project: bool | None = None

    @field_validator("exts")
    @classmethod
    def extensions(cls, values):
        return ["." + ext for ext in _extensions(values)]

    @model_validator(mode="after")
    def validate_conditions(self):
        self.folder = normalize_folder(self.folder)
        if not self.mount_id and (self.folder or not self.folder_recursive):
            raise ValueError("子目录筛选需要指定挂载目录")
        if self.min_size is not None and self.max_size is not None and self.min_size > self.max_size:
            raise ValueError("大小下限不能超过上限")
        self.name_contains = self.name_contains.strip()
        self.path_contains = self.path_contains.strip().replace("\\", "/")
        self.categories = list(dict.fromkeys(self.categories))
        if set(self.categories) - CATEGORY_META.keys():
            raise ValueError("请选择已有分类")
        if not (self.mount_id or self.categories or self.exts or self.name_contains or self.path_contains
                or self.min_size or self.max_size is not None or self.is_project is not None):
            raise ValueError("请至少设置一个有效的匹配条件")
        return self


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: CollectionName = "试跑"
    tag_id: Id
    enabled: bool = True
    rules: Conditions


class Create(Draft):
    name: CollectionName


class Patch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: CollectionName | None = None
    enabled: bool | None = None
    tag_id: Id | None = None
    rules: Conditions | None = None

    @model_validator(mode="after")
    def check_patch(self):
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("请提供要修改的字段")
        return self


class Confirmation(BaseModel, extra="forbid"):
    revision: str


def _summary(rules, mount):
    parts = []
    if rules["mount_id"]:
        parts.append("/".join(filter(None, [mount or "目录已移除", rules["folder"]])))
        if not rules["folder_recursive"]:
            parts.append("仅当前层")
    if rules["categories"]:
        parts.append("、".join(CATEGORY_META[c]["label"] for c in rules["categories"]))
    if rules["exts"]:
        parts.append("、".join(rules["exts"]))
    for key, label in (("name_contains", "文件名"), ("path_contains", "相对路径")):
        if rules[key]:
            parts.append(f"{label}含「{rules[key]}」")
    for key, sign in (("min_size", "≥"), ("max_size", "≤")):
        if rules[key] is not None:
            parts.append(f"{sign} {rules[key]:,} B")
    if rules["is_project"] is not None:
        parts.append("仅工程" if rules["is_project"] else "仅文件")
    return " · ".join(parts)


def _load(conn, rid=None, *, enabled_only=False):
    rows = conn.execute("""
        SELECT r.*, t.name AS tag_name, t.color AS tag_color, m.name AS mount_name
        FROM auto_tag_rules r JOIN tags t ON t.id=r.tag_id
        LEFT JOIN mounts m ON m.id=json_extract(r.rules_json,'$.mount_id')
        WHERE (? IS NULL OR r.id=?) AND (?=0 OR r.enabled=1) ORDER BY r.id DESC
    """, (rid, rid, enabled_only))
    result = []
    for row in rows:
        item = dict(row)
        item["rules"] = json.loads(item.pop("rules_json"))
        item["enabled"] = bool(item["enabled"])
        item["summary"] = _summary(item["rules"], item["mount_name"])
        result.append(item)
    if rid is not None and not result:
        raise HTTPException(404, "自动规则不存在")
    return result


def _validate(conn, draft):
    tag = conn.execute("SELECT name FROM tags WHERE id=?", (draft.tag_id,)).fetchone()
    if not tag:
        raise HTTPException(409, "目标标签不存在，请重新选择")
    mid = draft.rules.mount_id
    if mid and not conn.execute("SELECT 1 FROM mounts WHERE id=?", (mid,)).fetchone():
        raise HTTPException(409, "挂载目录已移除，请重新选择")
    return tag[0]


def _query(db, conn, item, mid=None):
    r = item["rules"]
    query = db.entry_query(
        conn, mount_id=mid or r["mount_id"], folder=r["folder"], folder_recursive=r["folder_recursive"],
        min_size=r["min_size"], max_size=r["max_size"],
        rules={"categories": r["categories"], "only_projects": r["is_project"]},
    )
    # SQLite LIKE folds ASCII only and treats % and _ as wildcards.
    if r["exts"] or r["name_contains"] or r["path_contains"]:
        conn.create_function("fold", 1, str.casefold, deterministic=True)
    if r["exts"]:
        query.where.append("fold(e.ext) IN (SELECT value FROM json_each(?))")
        query.params.append(json.dumps([ext.casefold() for ext in r["exts"]]))
    for key, column in (("name_contains", "e.name"), ("path_contains", "replace(e.rel_path,char(92),'/')")):
        if r[key]:
            query.where.append(f"instr(fold({column}),?) > 0")
            query.params.append(r[key].casefold())
    return query


def _record(conn, rid, matched, added, mid=None):
    conn.execute("""
        UPDATE auto_tag_rules SET last_run_at=?,last_matched=?,last_added=?,last_mount_id=? WHERE id=?
    """, (time.time(), matched, added, mid, rid))


def apply_scan(db, conn, mid, partial_paths):
    """A partial scan retains unseen rows. Never tag them from stale metadata."""
    items = [r for r in _load(conn, enabled_only=True) if r["rules"]["mount_id"] in (None, mid)]
    if not items:
        return
    if partial_paths is not None:
        conn.execute("CREATE TEMP TABLE scanned_paths(path TEXT PRIMARY KEY) WITHOUT ROWID")
        conn.executemany("INSERT INTO scanned_paths VALUES(?)", ((p,) for p in partial_paths))
    for item in items:
        query = _query(db, conn, item, mid)
        if partial_paths is not None:
            query.where.append("e.path IN (SELECT path FROM scanned_paths)")
        matched = conn.execute("SELECT COUNT(*) " + query.from_sql, query.params).fetchone()[0]
        added = conn.execute(
            "INSERT OR IGNORE INTO entry_tags(entry_id,tag_id,source) SELECT e.id,?,'auto' "
            + query.from_sql, [item["tag_id"], *query.params],
        ).rowcount
        _record(conn, item["id"], matched, added, mid)


def _evaluate(db, conn, items, *, applying=False):
    """Count distinct (entry, tag) pairs even when several rules share a target."""
    # Single-rule previews stream the result without retaining every matching ID.
    targets = Counter(item["tag_id"] for item in items)
    seen = set()
    total = new = 0
    pending = []
    samples = []
    revision = hashlib.sha256()
    for item in items:
        tid = item["tag_id"]
        revision.update(json.dumps([tid, item["tag_name"], item["rules"]], sort_keys=True).encode())
        query = _query(db, conn, item)
        rows = conn.execute("""
            SELECT e.id,e.indexed_at,
                   EXISTS(SELECT 1 FROM entry_tags WHERE entry_id=e.id AND tag_id=?) AS already_tagged
        """ + query.from_sql + " ORDER BY e.id", [tid, *query.params])
        matched = added = 0
        for row in rows:
            matched += 1
            pair = (row["id"], tid)
            if targets[tid] > 1:
                if pair in seen:
                    continue
                seen.add(pair)
            total += 1
            tagged = bool(row["already_tagged"])
            if not tagged:
                new += 1
                added += 1
                if applying:
                    pending.append(pair)
            # Re-indexing can replace the file at the same ID between preview and apply.
            revision.update(f"{row['id']}:{row['indexed_at']}:{int(tagged)},".encode())
            if len(samples) < 12:
                samples.append({"id": row["id"], "already_tagged": tagged, "tag_name": item["tag_name"]})
        if applying:
            _record(conn, item["id"], matched, added)
    if samples:
        details = {row["id"]: row for row in conn.execute("""
            SELECT e.id,e.name,m.name AS mount_name,e.rel_path,e.size
            FROM entries e JOIN mounts m ON m.id=e.mount_id WHERE e.id IN (SELECT value FROM json_each(?))
        """, (json.dumps([s["id"] for s in samples]),))}
        for sample in samples:
            sample.update(details[sample["id"]])
    return {
        "total_matched": total, "new_assignments": new, "already_tagged": total - new,
        "samples": samples, "revision": revision.hexdigest(),
    }, pending


def list_auto_tag_rules(db):
    with db.read_snapshot() as conn:
        return _load(conn)


def router(db, hub):
    api = APIRouter(prefix="/api/auto-tag-rules")

    def announce(message, receipt=None):
        db.log_activity("auto_tag_rules", message)
        hub.publish(event_type="auto_tag_rules", message=message, pending_proposals=db.count_pending_proposals(),
                    refresh_entries=bool(receipt), undo_token=(receipt or {}).get("undo_token"),
                    undo_seconds=(receipt or {}).get("undo_seconds", 0))

    @api.get("")
    def list_rules():
        return list_auto_tag_rules(db)

    @api.post("")
    def create(body: Create):
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            _validate(conn, body)
            now = time.time()
            cur = conn.execute("""
                INSERT INTO auto_tag_rules(name,enabled,tag_id,rules_json,created_at,updated_at)
                VALUES(?,?,?,?,?,?)
            """, (body.name, body.enabled, body.tag_id, body.rules.model_dump_json(), now, now))
            result = _load(conn, cur.lastrowid)[0]
        announce(f"已创建自动规则「{body.name}」")
        return result

    @api.patch("/{rid}")
    def edit(rid: Id, body: Patch):
        with db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            old = _load(conn, rid)[0]
            fields = {k: old[k] for k in Create.model_fields}
            draft = Create(**{**fields, **body.model_dump(exclude_unset=True)})
            if draft.enabled or draft.rules.model_dump() != old["rules"] or draft.tag_id != old["tag_id"]:
                _validate(conn, draft)
            if draft.rules.model_dump() != old["rules"] or draft.tag_id != old["tag_id"]:
                conn.execute("UPDATE auto_tag_rules SET last_run_at=NULL,last_matched=NULL,"
                             "last_added=NULL,last_mount_id=NULL WHERE id=?", (rid,))
            conn.execute("""
                UPDATE auto_tag_rules SET name=?,enabled=?,tag_id=?,rules_json=?,updated_at=? WHERE id=?
            """, (draft.name, draft.enabled, draft.tag_id, draft.rules.model_dump_json(), time.time(), rid))
            result = _load(conn, rid)[0]
        announce(f"已更新自动规则「{draft.name}」")
        return result

    @api.delete("/{rid}")
    def delete(rid: Id):
        with db.connect() as conn:
            if not conn.execute("DELETE FROM auto_tag_rules WHERE id=?", (rid,)).rowcount:
                raise HTTPException(404, "自动规则不存在")
        announce("已删除自动规则，保留已有标签")
        return {"ok": True}

    @api.post("/preview")
    def preview(body: Draft):
        with db.read_snapshot() as conn:
            item = {**body.model_dump(), "tag_name": _validate(conn, body)}
            return _evaluate(db, conn, [item])[0]

    @api.post("/preview-all")
    def preview_all():
        with db.read_snapshot() as conn:
            return _evaluate(db, conn, _load(conn, enabled_only=True))[0]

    @api.post("/{rid}/preview")
    def preview_saved(rid: Id):
        with db.read_snapshot() as conn:
            return _evaluate(db, conn, _load(conn, rid))[0]

    def execute(rid, confirmation):
        receipt = {}
        result = {}
        pairs = []

        def select(conn):
            items = _load(conn, rid, enabled_only=rid is None)
            if items and not items[0]["enabled"]:
                raise HTTPException(409, "请先启用该规则")
            plan, pending = _evaluate(db, conn, items, applying=True)
            if confirmation and confirmation.revision != plan["revision"]:
                raise HTTPException(409, "规则或命中结果已变化，请重新预览")
            result.update(plan)
            pairs.extend(pending)
            return list({eid for eid, _ in pairs})

        with db._batch_write(select, "tags", receipt) as conn:
            conn.executemany("INSERT INTO entry_tags(entry_id,tag_id,source) VALUES(?,?,'auto')", pairs)
        announce(f"自动规则已补标 {len(pairs)} 次，涉及 {receipt['changed']} 项", receipt)
        return {**result, **receipt, "updated": receipt["changed"]}

    @api.post("/apply-all")
    def apply_all(body: Confirmation | None = None):
        return execute(None, body)

    @api.post("/{rid}/apply")
    def apply(rid: Id, body: Confirmation | None = None):
        return execute(rid, body)

    return api
