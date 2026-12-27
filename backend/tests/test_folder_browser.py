from __future__ import annotations

import csv
import io
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.scanner import scan_mount


@pytest.fixture
def vault(tmp_path):
    root = tmp_path / "资料"
    for path, size in {
        "root.txt": 3, "docs/预算.txt": 4, "docs/图.jpg": 5,
        "docs/合同_%!/预算.txt": 6, "docs/合同_%!/一期/预算.txt": 7,
        "docs/合同_%!/一期/发票.md": 8, "docs/合同A12!/预算.txt": 9,
        "docs-2026/预算.txt": 10, "docs/代码/package.json": 2,
        "docs/代码/src/main.js": 11, "历史/消失.txt": 12,
    }.items():
        f = root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x" * size)
    app = create_app(db_path=tmp_path / "tmp.db", enable_watcher=False)
    db = app.state.db
    mid = db.create_mount(str(root), "临时资料")["id"]
    scan_mount(db, mid)
    with db.connect() as conn:
        conn.execute("UPDATE entries SET missing_since=1 WHERE name='消失.txt'")
        conn.execute("UPDATE entries SET rel_path=replace(rel_path,'/',char(92)) WHERE name='发票.md'")
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        yield db, mid, root, client


def test_index_only_tree_and_direct_projects(vault):
    db, mid, root, client = vault
    root.rename(root.with_name("offline"))  # Index must work with the drive disconnected.
    url = f"/api/mounts/{mid}/folders"
    tree = client.get(url).json()
    assert tree["breadcrumbs"] == [{"name": "临时资料", "rel_path": ""}]
    assert (tree["direct_count"], tree["direct_bytes"], tree["subfolder_count"]) == (1, 3, 2)
    assert [f["name"] for f in tree["folders"]] == ["docs", "docs-2026"]
    assert tree["folders"][0] == {
        "name": "docs", "rel_path": "docs", "count": 7, "bytes": 52,
        "direct_count": 3, "subfolder_count": 2,
    }
    assert (tree["count"], tree["bytes"]) == (9, 65)
    nested = client.get(url, params={"folder": r"docs\合同_%!", "folder_recursive": False}).json()
    assert nested["breadcrumbs"] == [
        {"name": "临时资料", "rel_path": ""}, {"name": "docs", "rel_path": "docs"},
        {"name": "合同_%!", "rel_path": "docs/合同_%!"},
    ]
    assert nested["folders"] == [{
        "name": "一期", "rel_path": "docs/合同_%!/一期", "count": 2,
        "bytes": 15, "direct_count": 2, "subfolder_count": 0,
    }]
    assert (nested["count"], nested["direct_count"]) == (3, 1)
    rows, total = db.query_entries(mount_id=mid, folder="docs", folder_recursive=False)
    assert total == 3 and {e["name"] for e in rows} == {"预算.txt", "图.jpg", "代码"}
    assert next(e for e in rows if e["name"] == "代码")["is_project"]
    assert db.query_entries(mount_id=mid, folder="doc")[1] == 0
    assert db.query_entries(mount_id=mid, folder=r"docs\合同_%!\一期")[1] == 2
    assert db.query_entries(mount_id=mid, folder="docs/代码")[1] == 0


def test_filtered_summary_one_snapshot(vault, monkeypatch):
    db, mid, _, client = vault
    tag = db.create_tag("合同")["id"]
    ids = [item["id"] for item in db.query_entries(q="预算")[0]]
    db.batch_update_tags(ids, [tag])
    db.batch_update_notes(ids, "核对")
    original = db.read_snapshot
    calls = []

    @contextmanager
    def snapshot():
        with original() as conn:
            calls.append(conn)
            assert conn.execute("PRAGMA query_only").fetchone()[0] == 1
            yield conn

    monkeypatch.setattr(db, "read_snapshot", snapshot)
    filters = dict(q="txt", exts="TXT", has_note=True, min_size=6, max_size=9, tag_id=tag)
    tree = client.post(f"/api/mounts/{mid}/folders", json=filters).json()
    assert len(calls) == 1
    assert tree["count"] == 3 and tree["bytes"] == 22 and tree["direct_count"] == 0
    assert tree["folders"][0]["name"] == "docs" and tree["folders"][0]["subfolder_count"] == 2
    assert client.get("/api/entries", params={**filters, "mount_id": mid}).json()["total"] == 3
    none = client.get(f"/api/mounts/{mid}/folders", params={"folder": "docs", "q": "文件名:不存在"}).json()
    assert none["folders"] == [] and none["count"] == 0 and len(none["breadcrumbs"]) == 2


@pytest.mark.parametrize("folder,recursive,count", [
    ("", False, 1), ("docs", True, 7), ("docs", False, 3), (r"docs\合同_%!", False, 1),
])
def test_saved_selection_edit_inventory_and_mirror(vault, folder, recursive, count):
    db, mid, root, client = vault
    scope = dict(mount_id=mid, folder=folder, folder_recursive=recursive)
    assert client.post("/api/search/saved", json={"name": "归档范围", "params": scope}).is_success
    saved = client.get("/api/search/saved").json()[0]["params"]
    assert saved["folder"] == folder.replace("\\", "/") and saved["folder_recursive"] is recursive
    page = client.post("/api/entries/search", json=saved).json()
    assert page["total"] == count
    selected = client.post("/api/entries/selection", json={**scope, "offset": 1, "limit": 1}).json()
    ids = [e["id"] for e in selected["items"]]
    assert ids == [e["id"] for e in page["items"]]
    edit = {"entry_ids": ids, "note": "已确认", "mode": "append"}
    url = "/api/entries/batch/notes"
    plan = client.post(url + "/preview", json=edit).json()
    receipt = client.post(url, json={**edit, "revision": plan["revision"]}).json()
    assert {e["id"] for e in db.query_entries(q="备注:已确认")[0]} == set(ids)
    assert client.post("/api/entries/batch/undo", json={"token": receipt["undo_token"]}).is_success
    assert db.query_entries(q="备注:已确认")[1] == 0
    response = client.post("/api/entries/inventory", json={"scope": saved, "expected": count})
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert [r["相对路径"] for r in rows] == [e["rel_path"] for e in page["items"]]
    target = root.parent / "mirror"
    body = dict(**scope, target_dir=str(target), preview=True)
    preview = client.post("/api/actions/export-mirror", json=body).json()
    assert preview["matched"] == preview["planned"] == count and not target.exists()
    outside = db.query_entries(mount_id=mid, folder="docs-2026")[0][0]["id"]
    assert client.post("/api/actions/export-mirror", json={**body, "entry_ids": [outside]}).status_code == 400
    assert client.post("/api/entries/inventory", json={
        "scope": saved, "expected": 1, "selected": [outside],
    }).status_code == 409


def test_space_drill_and_mount_isolation(vault):
    db, mid, root, client = vault
    other = root.parent / "另一盘"
    (other / "docs").mkdir(parents=True)
    (other / "docs/预算.txt").write_bytes(b"x")
    scan_mount(db, db.create_mount(str(other))["id"])
    buckets = client.get("/api/space-report").json()["folders"]
    assert len(buckets) == 4
    for b in buckets:
        nav = b["nav"]
        assert nav["folder"] == b["folder"] and nav["folderRecursive"] is bool(b["folder"])
        page = client.get("/api/entries", params={
            "mount_id": nav["mountId"], "folder": nav["folder"], "folder_recursive": nav["folderRecursive"],
        }).json()
        assert (page["total"], sum(e["size"] for e in page["items"])) == (b["count"], b["bytes"])
        if not b["folder"]:
            assert [item["name"] for item in page["items"]] == ["root.txt"]
    db.update_mount(mid, {"enabled": False})
    assert client.get(f"/api/mounts/{mid}/folders").status_code == 409
    assert client.get("/api/mounts/9999/folders").status_code == 404
    assert db.query_entries(mount_id=mid, folder="docs")[1] == 0


def test_bad_paths_cannot_widen_scope(vault):
    db, mid, _, client = vault
    for path in ("..", "docs/..", "docs/../x", r"docs\..\x", r"\share", "//nas", "/tmp",
                 "C:temp", r"C:\docs", "x/D:/foo", "./docs", "docs//x", "docs/", "x\x00y"):
        scope = {"mount_id": mid, "folder": path}
        with pytest.raises(ValueError):
            db.query_entries(**scope)
        assert client.get(f"/api/mounts/{mid}/folders", params={"folder": path}).status_code == 422
        assert client.get("/api/entries", params=scope).status_code == 422
        assert client.post("/api/search/saved", json={"name": "非法", "params": scope}).status_code == 422
    for scope in ({"folder": "docs"}, {"folder_recursive": False}):
        assert client.post("/api/entries/selection", json=scope).status_code == 422
        assert client.post("/api/entries/inventory", json={"scope": scope, "expected": 1}).status_code == 422
        assert client.post("/api/actions/export-mirror", json={**scope, "target_dir": "x"}).status_code == 422
