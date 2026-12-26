from __future__ import annotations

import os
import shutil

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.scanner import scan_mount

ORIGIN = "http://127.0.0.1:8765"


@pytest.fixture
def fixture(tmp_path):
    old = tmp_path / "a"
    new = tmp_path / "b"
    old.mkdir()
    new.mkdir()
    original = old / "原始清单.txt"
    original.write_text("original data")
    (old / "no-label.md").write_text("not annotated")
    app = create_app(tmp_path / "qa.db", enable_watcher=False)
    db = app.state.db
    a = db.create_mount(str(old))["id"]
    b = db.create_mount(str(new))["id"]
    scan_mount(db, a)
    source = db.query_entries(q="原始清单")[0][0]["id"]
    db.update_entry(source, note="记录保留", starred=True)
    db.batch_update_tags([source], [db.create_tag("复核")["id"]])
    target = new / "改名.txt"
    shutil.copy2(original, new / "另一个副本.txt")
    original.rename(target)
    (old / "no-label.md").unlink()
    scan_mount(db, a)
    scan_mount(db, b)
    tid = db.query_entries(q="改名")[0][0]["id"]
    with TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
        yield client, db, a, b, source, tid, target, original


def test_list_scope_and_candidates(fixture):
    c, db, a, b, sid, tid, path, old = fixture
    assert c.get("/api/missing").json()["total"] == 2
    data = c.get("/api/missing", params={"mount_id": a, "marked": True}).json()
    assert data["total"] == 1 and data["items"][0]["tags"] == ["复核"]
    for q in ("清单", "记录保留", "复核"):
        assert c.get("/api/missing", params={"q": q}).json()["items"][0]["id"] == sid
    assert c.get("/api/missing", params={"mount_id": b}).json()["total"] == 0
    assert c.get("/api/missing", params={"limit": 1, "offset": 1}).json()["items"]
    assert c.get(f"/api/missing/{sid}/candidates").json()["total"] == 2
    assert db.query_entries(q="原始清单")[1] == 0
    db.update_mount(b, {"enabled": False})
    assert c.get(f"/api/missing/{sid}/candidates").json()["total"] == 0
    db.update_mount(a, {"enabled": False})
    assert c.get("/api/missing").json()["total"] == 0
    assert c.get(f"/api/missing/{sid}/candidates").status_code == 409


def test_recover_only_selected_preserves_note_and_undo(fixture):
    c, db, a, b, sid, tid, path, old = fixture
    db.update_entry(tid, note="先有备注")
    url = f"/api/missing/{sid}"
    snapshot = path.stat()
    plan = c.post(url + "/preview", json={"target": tid}).json()
    assert (
        plan["conflict"]
        and plan["star"]
        and plan["tags"] == ["复核"]
        and not plan["note"]
    )
    assert not db.get_entry(tid)["starred"]
    body = {"target": tid, "token": plan["token"]}
    receipt = c.post(url + "/apply", json=body).json()
    assert c.post(url + "/apply", json=body).status_code == 409
    assert db.query_entries(q="标签:复核", mount_id=b)[1] == 1
    assert db.get_entry(tid)["note"] == "先有备注"
    assert not c.post(url + "/preview", json={"target": tid}).json()["token"]
    assert (
        c.post("/api/entries/batch/undo", json={"token": receipt["undo_token"]}).json()[
            "restored"
        ]
        == 1
    )
    assert not db.get_entry(tid)["starred"] and db.get_entry(tid)["note"] == "先有备注"
    assert c.get("/api/missing", params={"marked": True}).json()["total"] == 1
    assert path.stat().st_mtime_ns == snapshot.st_mtime_ns and not old.exists()


@pytest.mark.parametrize(
    "change",
    ["replacement", "edited", "returned", "disabled", "different_id", "expired"],
)
def test_revalidate_each_choice(fixture, change, monkeypatch):
    c, db, a, b, sid, tid, path, old = fixture
    url = f"/api/missing/{sid}"
    plan = c.post(url + "/preview", json={"target": tid}).json()
    dest = tid
    if change == "replacement":
        st = path.stat()
        path.write_bytes(b"x" * st.st_size)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
    if change == "edited":
        db.update_entry(tid, note="保留")
    if change == "returned":
        shutil.copy2(path, old)
        scan_mount(db, a)
    if change == "disabled":
        db.update_mount(b, {"enabled": False})
    if change == "different_id":
        dest = db.query_entries(q="另一个副本")[0][0]["id"]
    token = plan["token"] if change != "expired" else "invalid"
    assert (
        c.post(url + "/apply", json={"target": dest, "token": token}).status_code == 409
    )
    assert not db.get_entry(tid)["starred"]


def test_agent_annotations_survive_expiry_and_are_reported(fixture):
    c, db, a, b, sid, tid, path, old = fixture
    with db.connect() as conn:
        conn.execute(
            "UPDATE entries SET missing_since=1,starred=0,note='' WHERE missing_since IS NOT NULL"
        )
        conn.execute("UPDATE entry_tags SET source='agent' WHERE entry_id=?", (sid,))
    scan_mount(db, a)
    assert c.get("/api/space-report").json()["missing"] == {"amount": 1, "annotated": 1}
    assert c.get("/api/missing").json()["items"][0]["id"] == sid
