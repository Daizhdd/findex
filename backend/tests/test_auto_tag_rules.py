from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import Database
from app.main import create_app
from app.scanner import refresh_modified, scan_mount

API = "/api/auto-tag-rules"
UNDO = "/api/entries/batch/undo"


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "vault"
    for name in ("docs/A_%/Été.TXT", "docs/A_%/sub/été.txt", "docs/A_%2/été.txt",
                 "docs/A_%/été.pdf", "docs/A_%/other.txt", "root.txt"):
        p = root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"test")
    app = create_app(tmp_path / "db" / "test.db", enable_watcher=False)
    db = app.state.db
    mid = db.create_mount(str(root), name="资料库")["id"]
    scan_mount(db, mid)
    tid = db.create_tag("核对")["id"]
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as c:
        yield c, db, root, mid, tid


def create(c, tid, enabled=True, **rules):
    res = c.post(API, json=dict(name="复核", tag_id=tid, enabled=enabled, rules=rules))
    assert res.is_success, res.text
    return f"{API}/{res.json()['id']}"


@pytest.mark.parametrize("rules", [
    {}, {"folder_recursive": True}, {"folder_recursive": False}, {"min_size": 0},
    {"name_contains": "   "}, {"folder": "docs"}, {"categories": ["invalid"]}, {"exts": ["..txt"]},
    {"max_size": -1}, {"min_size": 4, "max_size": 3}, {"mount_id": 1, "folder": "/docs"},
    {"mount_id": 1, "folder": r"D:\docs"}, {"mount_id": 1, "folder": r"a\..\b"},
    {"mount_id": 1, "folder": r"\\server\docs"}, {"is_project": "false"}, {"unknown": True},
])
def test_invalid_conditions(vault, rules):
    c, _, _, _, tid = vault
    assert c.post(API, json=dict(name="x", tag_id=tid, rules=rules)).status_code == 422


def test_crud_and_references(vault):
    c, db, _, mid, tid = vault
    for tag, scope in ((tid + 999, mid), (tid, mid + 999)):
        body = dict(name="x", tag_id=tag, rules={"mount_id": scope})
        assert c.post(API, json=body).status_code == c.post(API + "/preview", json=body).status_code == 409
    url = create(c, tid, exts=["TXT", ".txt"])
    rule, = c.get(API).json()
    assert rule["enabled"] and rule["tag_name"] == "核对" and rule["tag_color"]
    assert rule["rules"]["exts"] == [".txt"] and ".txt" in rule["summary"]
    for patch in ({}, {"tag_id": None}, {"name": " "}, {"rules": {}}):
        assert c.patch(url, json=patch).status_code == 422
    assert c.patch(url, json={"tag_id": 999}).status_code == 409
    assert not c.patch(url, json={"enabled": False}).json()["enabled"]
    assert c.post(url + "/apply").status_code == 409
    assert c.patch(url, json={"name": "根文件", "enabled": True,
                              "rules": {"mount_id": mid, "folder_recursive": False}}).json()["name"] == "根文件"
    assert c.post(url + "/apply").json()["changed"] == 1
    assert c.get(API).json()[0]["last_matched"] == 1
    assert c.delete(url).is_success and not c.get(API).json()
    assert db.query_entries(tag_id=tid)[1] == 1
    assert c.post(url + "/preview").status_code == c.delete(url).status_code == 404


def test_all_filters_snapshot_manual_and_undo(vault, monkeypatch):
    c, db, root, mid, tid = vault
    rules = dict(mount_id=mid, folder=r"docs\A_%", categories=["document"], exts=["TxT"],
                 name_contains="ÉTÉ", path_contains=r"DOCS\A_%", min_size=4, max_size=4, is_project=False)
    first = db.query_entries(folder="docs/A_%", folder_recursive=False, mount_id=mid, q="Été.TXT")[0][0]
    db.batch_update_tags([first["id"]], [tid])
    url = create(c, tid, **rules)
    assert c.get(API).json()[0]["rules"]["folder"] == "docs/A_%"
    # Files can be offline. Neither the preview nor the apply needs to open the mount.
    root.rename(root.with_name("offline"))
    with monkeypatch.context() as patch:
        patch.setattr(db, "connect", lambda: pytest.fail("preview must use a read snapshot"))
        preview = c.post(API + "/preview", json={"tag_id": tid, "rules": rules}).json()
        assert c.post(url + "/preview").json() == preview
        assert preview["total_matched"] == 2 and preview["new_assignments"] == preview["already_tagged"] == 1
        assert {s["already_tagged"] for s in preview["samples"]} == {True, False}
        assert all(s["mount_name"] == "资料库" and s["size"] == 4 for s in preview["samples"])
        rules["folder_recursive"] = False
        assert c.post(API + "/preview", json={"tag_id": tid, "rules": rules}).json()["total_matched"] == 1
    assert db.query_entries(tag_id=tid)[1] == 1
    result = c.post(url + "/apply", json={"revision": preview["revision"]}).json()
    assert all(result[k] == v for k, v in preview.items())
    assert result["undo_seconds"] == 60 and result["changed"] == 1
    assert db.query_entries(tag_id=tid)[1] == 2
    assert c.post(url + "/apply", json={"revision": preview["revision"]}).status_code == 409
    assert c.post(url + "/apply").json()["changed"] == 0
    assert c.post(UNDO, json={"token": result["undo_token"]}).json()["restored"] == 1
    assert db.query_entries(tag_id=tid)[1] == 1
    assert db.get_entry(first["id"])["tags"][0]["source"] == "manual"


def test_all_rules_union_exclusions_and_undo_conflict(vault):
    c, db, root, mid, tid = vault
    other = root.parent / "disabled"
    other.mkdir()
    (other / "hidden.txt").write_bytes(b"")
    second = db.create_mount(str(other))["id"]
    scan_mount(db, second)
    db.update_mount(second, {"enabled": False})
    (root / "root.txt").unlink()
    for i in range(15):
        (root / f"{i}.txt").write_bytes(b"")
    scan_mount(db, mid)
    second_tag = db.create_tag("复查")["id"]
    create(c, tid, exts=["txt"])
    create(c, tid, is_project=False)
    create(c, second_tag, name_contains="other")
    create(c, second_tag, enabled=False, is_project=False)
    plan = c.post(API + "/preview-all").json()
    assert len(plan["samples"]) == 12 and plan["new_assignments"] == 21
    result = c.post(API + "/apply-all", json={"revision": plan["revision"]}).json()
    assert result["changed"] == 20 and result["new_assignments"] == 21
    with db.read_snapshot() as conn:
        assert conn.execute("SELECT COUNT(*) FROM entry_tags").fetchone()[0] == 21
    eid = db.query_entries(q="other")[0][0]["id"]
    db.set_entry_tags(eid, [second_tag])
    undo = c.post(UNDO, json={"token": result["undo_token"]}).json()
    assert undo["restored"] == 19 and undo["skipped"] == 1
    assert db.query_entries(tag_id=second_tag)[1] == 1


def test_incremental_scan_and_partial_scan(vault):
    c, db, root, mid, tid = vault
    first = db.query_entries(q="root.txt")[0][0]
    db.set_entry_tags(first["id"], [tid])
    url = create(c, tid, min_size=5)
    (root / "new.txt").write_bytes(b"longer")
    (root / "root.txt").write_bytes(b"longer")
    scan_mount(db, mid)
    assert db.query_entries(tag_id=tid)[1] == 2
    assert db.get_entry(first["id"])["tags"][0]["source"] == "manual"
    p = root / "docs/A_%/other.txt"
    p.write_bytes(b"longer")
    assert refresh_modified(db, mid, {p})
    assert db.query_entries(tag_id=tid)[1] == 3
    assert c.patch(url, json={"rules": {"is_project": False}}).is_success
    db.upsert_entries_for_mount(mid, [], error_count=1)
    assert db.query_entries(tag_id=tid)[1] == 3
    c.patch(url, json={"enabled": False})
    scan_mount(db, mid)
    assert db.query_entries(tag_id=tid)[1] == 3
    c.patch(url, json={"enabled": True})
    scan_mount(db, mid)
    assert db.query_entries(tag_id=tid)[1] == 7


@pytest.mark.parametrize("edit_after", [True, False])
def test_merge_undo_and_deletion_protection(vault, edit_after):
    c, db, _, _, tid = vault
    dest = db.create_tag("留存")["id"]
    rule = create(c, tid, enabled=False, is_project=True)
    create(c, dest, exts=["pdf"])
    prefix = f"/api/tags/{tid}"
    assert c.delete(prefix).status_code == 409
    assert not db.delete_tag(tid)
    assert "1 条自定义自动规则" in c.post(prefix + "/preview", json={"action": "delete"}).json()["detail"]
    action = dict(action="merge", target=dest)
    plan = c.post(prefix + "/preview", json=action).json()
    assert plan["auto_rule_count"] == 1 and plan["auto_rules"] == ["复核"]
    token = c.post(prefix + "/apply", json={**action, "revision": plan["revision"]}).json()["token"]
    assert [r["tag_id"] for r in c.get(API).json()] == [dest, dest]
    if edit_after:
        c.patch(rule, json={"name": "新规则"})
        assert c.post("/api/tags/undo", json={"token": token}).status_code == 409
    else:
        assert c.post("/api/tags/undo", json={"token": token}).is_success
        assert [r["tag_id"] for r in c.get(API).json()] == [dest, tid]


def test_folded_project_and_expired_undo(vault):
    c, db, root, mid, tid = vault
    project = root / "demo"
    project.mkdir()
    (project / "package.json").write_bytes(b"{}")
    (project / "index.ts").write_bytes(b"demo")
    scan_mount(db, mid)
    url = create(c, tid, categories=["project"], is_project=True)
    plan = c.post(url + "/preview").json()
    assert plan["total_matched"] == 1 and plan["samples"][0]["name"] == "demo"
    previous = c.app.state.event_hub.revision
    result = c.post(url + "/apply").json()
    assert c.app.state.event_hub.revision > previous
    assert db.query_entries(tag_id=tid)[1] == 1
    db._batch_undo.expires = 0
    assert c.post(UNDO, json={"token": result["undo_token"]}).status_code == 409
    assert db.query_entries(tag_id=tid)[1] == 1


def test_changed_file_invalidates_draft_confirmation(vault):
    c, db, root, mid, tid = vault
    draft = {"tag_id": tid, "rules": {"name_contains": "root.txt"}}
    plan = c.post(API + "/preview", json=draft).json()
    (root / "root.txt").write_bytes(b"new contents")
    scan_mount(db, mid)
    url = create(c, tid, **draft["rules"])
    assert c.post(url + "/apply", json={"revision": plan["revision"]}).status_code == 409
    assert db.query_entries(tag_id=tid)[1] == 0 and c.get(API).json()[0]["last_run_at"] is None


def test_upgrade_without_rules_table(tmp_path: Path):
    path = tmp_path / "old.db"
    db = Database(path)
    tag = db.create_tag("历史标签")
    with db.connect() as conn:
        conn.execute("DROP TABLE auto_tag_rules")
    for _ in range(2):
        db = Database(path)
        assert db.list_tags() == [tag]
        with db.read_snapshot() as conn:
            assert not conn.execute("SELECT * FROM auto_tag_rules").fetchall()
            assert not conn.execute("PRAGMA foreign_key_check").fetchall()
