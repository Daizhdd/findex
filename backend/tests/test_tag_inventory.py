import csv
import io

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.scanner import scan_mount


@pytest.fixture
def workspace(tmp_path):
    source = tmp_path / "vault"
    source.mkdir()
    (source / "采购合同.txt").write_text("untouched", encoding="utf-8")
    (source / "=2+3.txt").write_text("example", encoding="utf-8")
    app = create_app(tmp_path / "db" / "qa.db", enable_watcher=False)
    db = app.state.db
    mid = db.create_mount(str(source), name="资料")["id"]
    scan_mount(db, mid)
    eid = db.query_entries(q="采购")[0][0]["id"]
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as c:
        yield c, db, mid, eid


def apply(c, tid, body):
    prefix = f"/api/tags/{tid}"
    p = c.post(prefix + "/preview", json=body)
    assert p.is_success, p.text
    r = c.post(prefix + "/apply", json={**body, "revision": p.json()["revision"]})
    assert r.is_success, r.text
    return p.json(), r.json()["token"]


def test_rename_automatic_tag_survives_scan_and_undo(workspace):
    c, db, mid, eid = workspace
    auto = db.get_entry(eid)["tags"][0]
    col = db.create_collection("测试视图", "layers", "", {"tag_names": [auto["name"]]})
    p, token = apply(
        c, auto["id"], {"action": "edit", "name": "合同归档", "color": "#2352AB"}
    )
    assert p["collections"] == ["测试视图"] and p["affected"] == 1
    scan_mount(db, mid)
    assert db.get_collection(col["id"])["rules"]["tag_names"] == ["合同归档"]
    assert [r["name"] for r in db.get_entry(eid)["tags"]] == ["合同归档"]
    assert c.post("/api/tags/undo", json={"token": token}).is_success
    assert db.get_collection(col["id"])["rules"]["tag_names"] == [auto["name"]]
    assert db.get_entry(eid)["tags"][0] == auto


def test_merge_saved_scope_and_preserve_manual(workspace):
    c, db, mid, eid = workspace
    auto = db.get_entry(eid)["tags"][0]
    tid = db.create_tag("供应商")["id"]
    db.batch_update_tags([eid], [tid])
    assert c.delete(f"/api/tags/{tid}").status_code == 409
    c.post("/api/search/saved", json={"name": "仅供应商", "params": {"tag_id": tid}})
    col = db.create_collection(
        "采购", "layers", "", {"tag_names": ["供应商", "合同协议"]}
    )
    p, token = apply(c, tid, {"action": "merge", "target": auto["id"]})
    assert p["overlap"] == 1 and p["searches"] == ["仅供应商"]
    assert db.get_entry(eid)["tags"][0]["source"] == "manual"
    assert c.get("/api/search/saved").json()[0]["params"]["tag_id"] == auto["id"]
    assert db.get_collection(col["id"])["rules"]["tag_names"] == ["合同协议"]
    assert c.post("/api/tags/undo", json={"token": token}).is_success
    assert c.get("/api/search/saved").json()[0]["params"]["tag_id"] == tid
    assert len(db.get_entry(eid)["tags"]) == 2


def test_impact_conflict_and_delete_only_unused(workspace):
    c, db, mid, eid = workspace
    tid = db.create_tag("复查")["id"]
    action = {"action": "delete"}
    url = f"/api/tags/{tid}"
    before = c.post(url + "/preview", json=action).json()
    db.batch_update_tags([eid], [tid])
    assert (
        c.post(
            url + "/apply", json={**action, "revision": before["revision"]}
        ).status_code
        == 409
    )
    _, token = apply(c, tid, {"action": "edit", "name": "验收记录", "color": "#BBBBBB"})
    db.batch_update_tags([eid], [tid], "remove")
    assert c.post("/api/tags/undo", json={"token": token}).status_code == 409
    _, token = apply(c, tid, action)
    assert c.post("/api/tags/undo", json={"token": token}).is_success
    assert any(t["id"] == tid for t in db.list_tags())


def test_csv_scope_privacy_and_formula_guard(workspace):
    c, db, mid, eid = workspace
    db.update_entry(eid, note="  +SUM(1,2)\n多行备注")
    endpoint = "/api/entries/inventory"
    payload = {
        "scope": {"mount_id": mid, "sort_by": "name", "sort_dir": "asc", "limit": 1},
        "expected": 2,
    }
    r = c.post(endpoint, json=payload)
    assert r.is_success and r.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(rows) == 2 and rows[0]["文件名"] == "'=2+3.txt"
    assert (
        "完整路径" not in rows[0]
        and "手工备注" not in rows[0]
        and "智能摘要" not in rows[0]
    )
    selected = {
        **payload,
        "notes": True,
        "absolute": True,
        "summaries": True,
        "selected": [eid],
        "expected": 1,
    }
    r = c.post(endpoint, json=selected)
    row = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))[0]
    assert row["手工备注"] == "'  +SUM(1,2)\n多行备注"
    assert row["完整路径"] == db.get_entry(eid)["path"]
    assert row["标签"] == "合同协议" and row["智能摘要"] == ""
    assert c.post(endpoint, json={**payload, "expected": 1}).status_code == 409
    assert (
        c.post(endpoint, json={**selected, "scope": {"q": "不匹配"}}).status_code == 409
    )
