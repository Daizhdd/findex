from __future__ import annotations

import json
import secrets
import threading
import time
from datetime import date

from fastapi import HTTPException

from . import providers
from .extractor import extract
from .providers import ModelError, Profile, Result


class StopBatch(Exception):
    pass


def daily(conn):
    row = conn.execute("SELECT spent FROM ai_usage WHERE day=?", (date.today().isoformat(),)).fetchone()
    return row[0] if row else 0


def apply_tag(conn, batch, eid, tag):
    name = tag["name"]
    conn.execute("INSERT OR IGNORE INTO tags(name,color,created_at) VALUES(?, '#2D7554',?)",
                 (name, time.time()))
    inserted = conn.execute(
        "INSERT OR IGNORE INTO entry_tags(entry_id,tag_id,source) SELECT ?,id,? FROM tags WHERE name=?",
        (eid, f"ai:{batch}", name))
    tag["state"] = "accepted" if inserted.rowcount else "existing"


class Assistant:
    def __init__(self, db, hub):
        self.db, self.hub = db, hub
        self.directory = db.db_path.parent
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.previews = {}
        self.worker = None
        self.next_call = 0.0

    def recover(self):
        # Never re-send an interrupted request after a process restart.
        with self.db.connect() as conn:
            conn.execute("UPDATE ai_batches SET status='stopped',message='应用退出，未完成项可重新预估' "
                         "WHERE status='running'")
            conn.execute("UPDATE ai_items SET status='skipped' WHERE status='pending'")

    def shutdown(self):
        self.cancelled.set()
        if self.worker:
            self.worker.join(timeout=1)

    def profile(self):
        with self.db.connect() as conn:
            row = conn.execute("SELECT profile FROM ai_settings").fetchone()
            p = Profile.model_validate_json(row[0]) if row else Profile()
            p.policies = dict(conn.execute("SELECT mount_id,policy FROM ai_policies"))
            return p

    def save(self, profile, key):
        with self.lock, self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute("SELECT 1 FROM ai_batches WHERE status='running'").fetchone():
                raise HTTPException(409, "请等待当前任务结束再更改设置")
            ids = {row[0] for row in conn.execute("SELECT id FROM mounts")}
            if not profile.policies.keys() <= ids:
                raise HTTPException(409, "挂载目录有变化，请重新打开设置")
            conn.execute("INSERT OR REPLACE INTO ai_settings VALUES(1,?)",
                         (profile.model_dump_json(exclude={"policies"}),))
            conn.execute("DELETE FROM ai_policies")
            conn.executemany("INSERT INTO ai_policies VALUES(?,?)", profile.policies.items())
            providers.store_key(self.directory, profile.endpoint, key)
            self.previews.clear()

    def settings(self):
        p = self.profile()
        try:
            has_key = bool(providers.get_key(self.directory, p))
        except (ValueError, OSError):
            has_key = False
        with self.db.connect() as conn:
            history = [dict(r) for r in conn.execute("SELECT * FROM ai_batches ORDER BY id DESC LIMIT 30")]
            return {"profile": p, "has_key": has_key, "today": daily(conn), "history": history}

    def history(self, before: int):
        with self.db.read_snapshot() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM ai_batches WHERE id < ? ORDER BY id DESC LIMIT 30", (before,))]

    def preview(self, ids):
        profile = self.profile()
        rows, skipped, seen, total = [], [], set(), 0
        for eid in dict.fromkeys(ids):
            try:
                row = extract(self.db, eid, profile)
            except (OSError, ValueError, RuntimeError, KeyError) as exc:
                skipped.append({"entry_id": eid, "reason": str(exc) if type(exc) is ValueError else "文件不可用"})
                continue
            fp = row["fingerprint"]
            with self.db.connect() as conn:
                hit = fp in seen or conn.execute("SELECT 1 FROM ai_cache WHERE fingerprint=?", (fp,)).fetchone()
            row["cached"] = bool(hit)
            if not hit:
                total += row["tokens"]
            seen.add(fp)
            rows.append(row)
        with self.lock, self.db.connect() as conn:
            token = secrets.token_urlsafe(24)
            now = time.monotonic()
            self.previews = {k: v for k, v in list(self.previews.items())[-15:] if v[0] > now}
            self.previews[token] = (now + 300, profile, [
                {k: v for k, v in r.items() if k != "document"} for r in rows])
            available = min(profile.batch_limit, profile.daily_limit - daily(conn))
            return {"token": token, "tokens": total, "available": max(0, available),
                    "allowed": bool(rows) and total <= available, "skipped": skipped,
                    "profile": profile,
                    "items": [{k: r[k] for k in ("entry_id", "name", "kind", "cached", "tokens", "document")} for r in rows]}

    def start(self, token):
        with self.lock:
            preview = self.previews.pop(token, None)
            if not preview or preview[0] < time.monotonic() or preview[1] != self.profile():
                raise HTTPException(409, "预估已失效，请重新预估")
            _, profile, rows = preview
            if not rows:
                raise HTTPException(400, "没有可分析的条目")
            if self.worker and self.worker.is_alive():
                raise HTTPException(409, "已有分析任务，请稍候")
            key = providers.get_key(self.directory, profile)
            if not profile.local and not key and any(not r["cached"] for r in rows):
                raise HTTPException(400, "请在「模型与隐私」填写 API 密钥")
            with self.db.connect() as conn:
                conn.execute("BEGIN IMMEDIATE")
                total = sum(r["tokens"] for r in rows if not r["cached"])
                if total > min(profile.batch_limit, profile.daily_limit - daily(conn)):
                    raise HTTPException(409, "超出本批或今日预算，请缩小选择范围")
                batch = conn.execute("INSERT INTO ai_batches(created,model,status) VALUES(?,?,'running')",
                                     (time.time(), profile.model)).lastrowid
                conn.executemany("INSERT INTO ai_items(batch_id,entry_id,status,fingerprint,identity,kind) "
                                 "VALUES(?,?,'pending',?,?,?)",
                                 [(batch, r["entry_id"], r["fingerprint"], r["identity"], r["kind"]) for r in rows])
            self.cancelled.clear()
            self.worker = threading.Thread(target=self.run, args=(batch, profile, key, rows),
                                           name="findex-ai", daemon=True)
            self.worker.start()
            return {"id": batch}

    def reserve(self, batch, profile, tokens):
        if self.cancelled.is_set():
            raise StopBatch("已取消")
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            spent = conn.execute("SELECT spent FROM ai_batches WHERE id=? AND status='running'", (batch,)).fetchone()
            if not spent or tokens + spent[0] > profile.batch_limit or tokens + daily(conn) > profile.daily_limit:
                raise StopBatch("达到预算上限，已停止派发")
            conn.execute("UPDATE ai_batches SET spent=spent+? WHERE id=?", (tokens, batch))
            conn.execute("INSERT INTO ai_usage VALUES(?,?) ON CONFLICT(day) DO UPDATE SET spent=spent+excluded.spent",
                         (date.today().isoformat(), tokens))
        self.next_call = time.monotonic() + 60 / profile.rpm

    def analyze_one(self, batch, profile, key, row):
        eid, fp = row["entry_id"], row["fingerprint"]

        def checked():
            item = extract(self.db, eid, profile)
            if item["fingerprint"] != fp or item["identity"] != row["identity"]:
                raise ValueError("文件已变化，请重新预估")
            return item

        with self.db.connect() as conn:
            hit = conn.execute("SELECT result FROM ai_cache WHERE fingerprint=?", (fp,)).fetchone()
        if hit:
            result = Result.model_validate_json(hit[0])
        else:
            document = checked()["document"]

            def reserve():
                delay = self.next_call - time.monotonic()
                if delay > 0:
                    if self.cancelled.wait(delay):
                        raise StopBatch("已取消")
                    checked()
                self.reserve(batch, profile, row["tokens"])

            def report(sent, received):
                with self.db.connect() as conn:
                    conn.execute("INSERT INTO ai_meter VALUES(?,?,?) ON CONFLICT(batch_id) DO UPDATE SET "
                                 "input_tokens=input_tokens+excluded.input_tokens,"
                                 "output_tokens=output_tokens+excluded.output_tokens", (batch, sent, received))

            result = providers.analyze(profile, key, document, reserve, report)
        if self.cancelled.is_set():
            raise StopBatch("已取消")
        checked()
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            entry = conn.execute("SELECT e.* FROM active_entries e JOIN mounts m ON m.id=e.mount_id "
                                 "WHERE e.id=? AND m.enabled=1", (eid,)).fetchone()
            if not entry or json.dumps(self.db._entry_identity(entry)) != row["identity"]:
                raise ValueError("条目已失效")
            if not hit:
                conn.execute("INSERT OR REPLACE INTO ai_cache VALUES(?,?,?)",
                             (fp, result.model_dump_json(), time.time()))
            skip = {r[0] for r in conn.execute(
                "SELECT name FROM ai_feedback WHERE entry_id=? UNION SELECT t.name FROM tags t "
                "JOIN entry_tags et ON t.id=et.tag_id WHERE et.entry_id=?", (eid, eid))}
            tags = []
            for suggestion in result.tags:
                if suggestion.name in skip:
                    continue
                skip.add(suggestion.name)
                tag = {**suggestion.model_dump(), "state": "pending"}
                if profile.automatic and suggestion.confidence >= profile.threshold:
                    apply_tag(conn, batch, eid, tag)
                tags.append(tag)
            conn.execute("UPDATE ai_items SET status='done',summary=?,tags=?,cached=? WHERE batch_id=? AND entry_id=?",
                         (result.summary, json.dumps(tags), bool(hit), batch, eid))

    def run(self, batch, profile, key, rows):
        failures = 0
        status, message = "completed", ""
        try:
            for row in rows:
                if self.cancelled.is_set():
                    raise StopBatch("已取消")
                try:
                    self.analyze_one(batch, profile, key, row)
                    failures = 0
                except StopBatch:
                    raise
                except Exception as exc:
                    failures += 1
                    reason = str(exc) if type(exc) in (ValueError, ModelError) else "文件读取或模型处理失败"
                    with self.db.connect() as conn:
                        conn.execute("UPDATE ai_items SET status='failed',error=? WHERE batch_id=? AND entry_id=?",
                                     (reason, batch, row["entry_id"]))
                    if isinstance(exc, ModelError) and exc.status in (401, 402, 403, 429):
                        raise StopBatch("授权失败，请检查 API 密钥" if exc.status in (401, 403) else reason)
                    if failures >= 5:
                        raise StopBatch("连续失败 5 次，已暂停派发")
        except StopBatch as exc:
            status, message = "stopped", str(exc)
        except Exception:
            status, message = "stopped", "任务异常中断"
        finally:
            with self.db.connect() as conn:
                conn.execute("UPDATE ai_items SET status='skipped' WHERE batch_id=? AND status='pending'", (batch,))
                conn.execute("UPDATE ai_batches SET status=?,message=? WHERE id=?", (status, message, batch))
            self.notify("智能整理任务已结束")

    def notify(self, message):
        self.hub.publish(event_type="ai_update", message=message, pending_proposals=self.db.count_pending_proposals())

    def detail(self, batch):
        with self.db.connect() as conn:
            row = conn.execute("SELECT b.*,m.input_tokens,m.output_tokens FROM ai_batches b "
                               "LEFT JOIN ai_meter m ON m.batch_id=b.id WHERE b.id=?", (batch,)).fetchone()
            if not row:
                raise HTTPException(404, "分析任务不存在")
            items = conn.execute(
                "SELECT i.entry_id,e.name,i.status,i.kind,i.summary,i.error,i.tags,i.cached,"
                "EXISTS(SELECT 1 FROM ai_current c WHERE c.entry_id=i.entry_id AND c.batch_id=i.batch_id) AS current "
                "FROM ai_items i JOIN entries e ON e.id=i.entry_id WHERE i.batch_id=? ORDER BY i.entry_id", (batch,))
            return {**dict(row), "items": [{**dict(r), "tags": json.loads(r["tags"])} for r in items]}

    def decide(self, batch, eid, name, accept):
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            rows = conn.execute(
                "SELECT i.* FROM ai_current i JOIN active_entries e ON e.id=i.entry_id "
                "JOIN mounts m ON m.id=e.mount_id WHERE i.batch_id=? AND m.enabled=1 "
                "AND (? IS NULL OR i.entry_id=?)", (batch, eid, eid)).fetchall()
            changed = 0
            for row in rows:
                tags = json.loads(row["tags"])
                entry_id = row["entry_id"]
                for tag in tags:
                    if tag["state"] != "pending" or (name is not None and tag["name"] != name):
                        continue
                    if accept:
                        apply_tag(conn, batch, entry_id, tag)
                    else:
                        conn.execute("INSERT OR IGNORE INTO ai_feedback VALUES(?,?)", (entry_id, tag["name"]))
                        tag["state"] = "rejected"
                    changed += 1
                conn.execute("UPDATE ai_items SET tags=? WHERE batch_id=? AND entry_id=?",
                             (json.dumps(tags), batch, entry_id))
            if not changed:
                raise HTTPException(409, "建议已变化，请刷新后重试")
        self.notify("已更新标签建议")
        return {"changed": changed}

    def rollback(self, batch):
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            updated = conn.execute("UPDATE ai_batches SET status='reverted' WHERE id=? AND status IN ('completed','stopped')",
                                   (batch,))
            if not updated.rowcount:
                raise HTTPException(409, "此任务暂时无法撤销")
            removed = conn.execute("DELETE FROM entry_tags WHERE source=? AND entry_id IN "
                                   "(SELECT entry_id FROM ai_items WHERE batch_id=? AND status='done')",
                                   (f"ai:{batch}", batch)).rowcount
            conn.execute("UPDATE ai_items SET status='reverted' WHERE batch_id=? AND status='done'", (batch,))
            # Older suggestions may become current again. Keep subsequent user rejections.
            for row in conn.execute(
                "SELECT i.* FROM ai_current i WHERE i.entry_id IN (SELECT entry_id FROM ai_items WHERE batch_id=?)",
                (batch,),
            ).fetchall():
                rejected = {x[0] for x in conn.execute("SELECT name FROM ai_feedback WHERE entry_id=?", (row["entry_id"],))}
                tags = json.loads(row["tags"])
                for tag in tags:
                    if tag["state"] == "pending" and tag["name"] in rejected:
                        tag["state"] = "rejected"
                conn.execute("UPDATE ai_items SET tags=? WHERE batch_id=? AND entry_id=?",
                             (json.dumps(tags), row["batch_id"], row["entry_id"]))
        self.notify("已撤销本批智能整理")
        return {"removed": removed}
