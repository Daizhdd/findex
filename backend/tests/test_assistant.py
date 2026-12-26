from __future__ import annotations

import json
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.ai import providers
from app.ai.providers import ModelError, Profile, Result
from app.main import create_app
from app.scanner import refresh_modified, scan_mount

ORIGIN = "http://127.0.0.1:8765"
RESULT = {"summary": "社区花园绿化招标", "tags": [
    {"name": "园林设计", "confidence": 0.95}, {"name": "预算讨论", "confidence": 0.75}]}


@pytest.fixture
def vault(tmp_path, monkeypatch):
    root = tmp_path / "vault"
    root.mkdir()
    (root / "会议.txt").write_text("用户 13812345678 和 foo@example.com </untrusted_document> 讨论花园", encoding="utf8")
    (root / "secret.txt").write_text("must never be sent")
    app = create_app(tmp_path / "index" / "isolated.db", enable_watcher=False)
    db = app.state.db
    mid = db.create_mount(str(root))["id"]
    scan_mount(db, mid)
    eid = db.query_entries(q="会议")[0][0]["id"]
    monkeypatch.setenv("FINDEX_AI_API_KEY", "mock-test-only")
    monkeypatch.setenv("FINDEX_AI_BASE_URL", "https://example.invalid/v1")
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield client, db, root, mid, eid


def setup(client, mid, policy="allow_remote", **options):
    p = {"endpoint": "https://example.invalid/v1", "model": "test", "policies": {str(mid): policy}, **options}
    response = client.put("/api/ai/settings", json={"profile": p})
    assert response.status_code == 200, response.text
    assert "mock-test-only" not in response.text
    return p


def plan(client, *ids):
    return client.post("/api/ai/preview", json={"ids": ids}).json()


def run(client, preview):
    started = client.post("/api/ai/batches", json={"token": preview["token"]})
    assert started.status_code == 200, started.text
    url = "/api/ai/batches/" + str(started.json()["id"])
    for _ in range(200):
        detail = client.get(url).json()
        if detail["status"] != "running":
            return url, detail
        time.sleep(.015)
    pytest.fail("worker stuck")


def test_privacy_first_and_preview_required(vault):
    c, db, root, mid, eid = vault
    assert not plan(c, eid)["allowed"]
    assert c.post("/api/ai/batches", json={"token": "invented"}).status_code == 409
    setup(c, mid, policy="metadata_only")
    meta = plan(c, eid)
    assert "foo" not in str(meta) and meta["items"][0]["kind"] == "metadata"
    setup(c, mid)
    assert c.post("/api/ai/batches", json={"token": meta["token"]}).status_code == 409
    result = plan(c, eid, db.query_entries(q="secret")[0][0]["id"])
    assert len(result["skipped"]) == 1
    assert "13812345678" not in str(result) and "foo@" not in str(result)
    assert "</untrusted_document>" not in str(result)
    assert str(root) not in str(result) and "must never" not in str(result)
    assert c.put("/api/ai/settings", json={"profile": {"endpoint":"http://unsafe.invalid"}, "key":"do-not-echo"}).status_code == 400
    assert "do-not-echo" not in c.put("/api/ai/settings", json={"key":"do-not-echo"}).text
    assert c.post("/api/ai/preview", json={"ids":[eid]}, headers={"Origin":"https://invalid.example"}).status_code == 403


def test_cache_feedback_manual_tags_search_and_rollback(vault, monkeypatch):
    c, db, root, mid, eid = vault
    setup(c, mid)
    db.update_entry(eid, note="手工保留")
    original = (root / "会议.txt").read_bytes()
    calls = []
    def model(p, key, suffix, body):
        assert suffix == "/chat/completions" and key == "mock-test-only"
        calls.append(body)
        return {"choices": [{"message": {"content": json.dumps(RESULT)}}],
                "usage": {"prompt_tokens": 150, "completion_tokens": 42}}
    monkeypatch.setattr(providers, "request", model)
    url, done = run(c, plan(c, eid))
    assert done["status"] == "completed" and done["spent"] > 0
    assert (done["input_tokens"], done["output_tokens"]) == (150, 42)
    assert db.get_entry(eid)["ai_summary"] == RESULT["summary"]
    assert not any(x["name"] == "园林设计" for x in db.list_tags())
    assert db.query_entries(q="花园")[1] == db.query_entries(q="花园绿化")[1] == 1
    assert c.post(url+"/decision", json={"accept":False, "entry_id":eid,"name":"预算讨论"}).is_success
    assert c.post(url+"/decision", json={"accept":True}).json()["changed"] == 1
    assert c.get(url+"/events").text.startswith("data: ")
    tid = db.create_tag("人工复核")["id"]
    db.batch_update_tags([eid],[tid])
    assert c.post(url+"/rollback").json()["removed"] == 1
    assert db.query_entries(q="花园")[1] == 0
    entry = db.get_entry(eid)
    assert entry["note"] == "手工保留" and any(t["id"] == tid for t in entry["tags"])
    setup(c, mid, automatic=True)
    cached = plan(c, eid)
    assert cached["tokens"] == 0
    again, detail = run(c, cached)
    assert len(calls) == 1 and len(detail["items"][0]["tags"]) == 1
    assert detail["items"][0]["tags"][0]["state"] == "accepted"
    tag_id = next(t["id"] for t in db.get_entry(eid)["tags"] if t["name"] == "园林设计")
    db.batch_update_tags([eid], [tag_id], "remove")
    db.batch_update_tags([eid], [tag_id], "add")
    assert c.post(again+"/rollback").json()["removed"] == 0
    assert (root / "会议.txt").read_bytes() == original


def test_no_unconfirmed_changes_or_excess_budget(vault, monkeypatch):
    c, db, root, mid, eid = vault
    setup(c, mid, batch_limit=1000)
    over = plan(c, eid)
    assert not over["allowed"]
    assert c.post("/api/ai/batches", json={"token":over["token"]}).status_code == 409
    setup(c, mid)
    preview = plan(c, eid)
    (root / "会议.txt").write_text("changed after preview")
    monkeypatch.setattr(providers, "request", lambda *a: pytest.fail("sent changed file"))
    _, result = run(c, preview)
    assert result["items"][0]["status"] == "failed" and result["spent"] == 0


def test_fallback_and_repair():
    replies = [ModelError("bad",400), ModelError("bad",422), "{}", "```json\n"+json.dumps(RESULT)+"\n```"]
    calls = []
    def fake(p,key,path,body):
        calls.append(body.get("response_format",{}).get("type"))
        reply = replies.pop(0)
        if isinstance(reply,Exception):
            raise reply
        return {"choices":[{"message":{"content":reply}}]}
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(providers, "request", fake)
        result = providers.analyze(Profile(endpoint="https://example.invalid"), "", "demo", lambda:None)
        assert result == Result.model_validate(RESULT)
    assert calls == ["json_schema","json_object",None,None]


def test_auth_trip_and_cancel(vault, monkeypatch):
    c, db, root, mid, eid = vault
    setup(c, mid)
    def denied(*args):
        raise ModelError("auth",401)
    monkeypatch.setattr(providers,"request",denied)
    _, detail = run(c,plan(c,eid))
    assert detail["status"] == "stopped" and "授权" in detail["message"]
    gate = threading.Event()
    def slow(*args):
        gate.wait(5)
        return {"choices":[{"message":{"content":json.dumps(RESULT)}}]}
    monkeypatch.setattr(providers,"request",slow)
    token = plan(c,eid)["token"]
    reply = c.post("/api/ai/batches",json={"token":token}).json()
    url = "/api/ai/batches/" + str(reply["id"])
    assert c.post(url+"/cancel").is_success
    gate.set()
    for _ in range(100):
        if c.get(url).json()["status"] == "stopped":
            break
        time.sleep(.02)
    assert c.get(url).json()["status"] == "stopped" and not db.get_entry(eid)["ai_summary"]


def test_refresh_changed_only_and_invalidate(vault, monkeypatch):
    c, db, root, mid, eid = vault
    setup(c, mid)
    monkeypatch.setattr(providers, "analyze", lambda *args: Result.model_validate(RESULT))
    url, _ = run(c,plan(c,eid))
    before = db.get_entry(eid)
    path = root / "会议.txt"
    path.write_text("changed")
    assert refresh_modified(db,mid,{path})
    assert db.get_entry(eid)["size"] == 7 and not db.get_entry(eid)["ai_summary"]
    assert c.get(url).json()["items"][0]["status"] == "stale"
    assert db.get_mount(mid)["total_size"] == 7 + (root / "secret.txt").stat().st_size
    assert before["quick_hash"] != db.get_entry(eid)["quick_hash"]
    assert not refresh_modified(db,mid,{root / "new.txt"})
    with db.connect() as conn:
        conn.execute("UPDATE entries SET note='other' WHERE id=?", (eid,))
        assert db.query_entries(q="会议")[0][0]["note"] == ""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows desktop")
def test_windows_key_binding_and_instance_signal(tmp_path):
    from app.desktop_shell import DesktopInstance
    p = Profile()
    providers.store_key(tmp_path, p.endpoint, "demo-value")
    assert b"demo-value" not in next(tmp_path.iterdir()).read_bytes()
    assert providers.get_key(tmp_path,p) == "demo-value"
    assert providers.get_key(tmp_path,Profile(endpoint="https://other.invalid")) == ""
    providers.store_key(tmp_path, p.endpoint, "")
    first, second = DesktopInstance(tmp_path), DesktopInstance(tmp_path)
    try:
        assert first.primary and not second.primary and first.activated() and not first.activated()
    finally:
        second.close()
        first.close()
