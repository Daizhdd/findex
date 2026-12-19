import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    app = create_app(db_path=tmp_path / "index.db", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as c:
        yield c


def test_preview_edit_and_duplicate_with_tag_and_note_filters(client, tmp_path):
    root = tmp_path / "files"
    folder = root / "本月"
    folder.mkdir(parents=True)
    for name in ("invoice.pdf", "report.pdf", "empty.pdf", "report.txt"):
        (folder / name).write_bytes(b"")
    assert client.post("/api/mounts", json={"path": str(root)}).status_code == 200
    entries = {e["name"]: e["id"] for e in client.get("/api/entries").json()["items"]}
    tag = client.post("/api/tags", json={"name": "项目 A, 复核"}).json()
    report = "/api/entries/" + str(entries["report.pdf"])
    assert client.put(report + "/tags", json={"tag_ids": [tag["id"]]}).status_code == 200
    assert client.patch(report, json={"note": "已核对", "starred": True}).status_code == 200

    # Both automatic and manual labels qualify. The comma is part of a single label.
    rules = {"path_contains": "本月", "exts": ["PDF", ".pdf"], "max_size": 0,
             "tag_names": [tag["name"], "发票账单"], "has_tags": True, "only_projects": False}
    body = {"name": "  本月资料  ", "icon": "folder-git", "rules": rules}
    preview = client.post("/api/collections/preview", json=body).json()
    assert {item["name"] for item in preview["sample"]} == {"invoice.pdf", "report.pdf"}
    saved = client.post("/api/collections", json=body).json()
    assert saved["name"] == "本月资料" and saved["count"] == preview["total"] == 2
    assert saved["rules"]["exts"] == [".pdf"]
    copied = client.post("/api/collections", json={**body, "name": "本月资料 副本"}).json()
    assert copied["id"] != saved["id"]

    endpoint = f"/api/collections/{saved['id']}"
    changed = {**rules, "has_note": True, "only_starred": True}
    updated = client.patch(endpoint, json={"name": "已复核", "rules": changed}).json()
    assert updated["count"] == 1 and updated["icon"] == "folder-git"
    assert updated["created_at"] == saved["created_at"]
    scope = {"collection_id": saved["id"]}
    found = client.get("/api/entries", params=scope).json()
    assert [item["name"] for item in found["items"]] == ["report.pdf"]
    for opposite in ({"has_note": False}, {"has_tags": False}):
        assert client.post("/api/entries/search", json={**scope, **opposite}).json()["total"] == 0
    mirror = client.post("/api/actions/export-mirror", json={
        **scope, "target_dir": str(tmp_path / "output"), "preview": True,
    }).json()
    assert mirror["matched"] == 1
    assert client.patch(report, json={"note": " \n"}).status_code == 200
    assert client.get("/api/entries", params=scope).json()["total"] == 0
    listed = {c["id"]: c for c in client.get("/api/overview").json()["collections"]}
    assert listed[copied["id"]] == copied
    assert listed[saved["id"]]["count"] == 0

    # Replacing the rules clears the old tag names and star restriction.
    missing = client.patch(endpoint, json={"rules": {"has_tags": False, "has_note": False}}).json()
    assert missing["count"] == 2
    assert missing["rules"]["tag_names"] == []
    assert client.get("/api/entries", params={**scope, "has_tags": True}).json()["total"] == 0


def test_name_conflict_and_stale_edits_do_not_overwrite(client):
    first, other = client.get("/api/collections").json()[:2]
    endpoint = f"/api/collections/{first['id']}"
    conflict = {"name": " " + other["name"] + " ", "rules": {"only_starred": True}}
    for response in (client.post("/api/collections", json=conflict), client.patch(endpoint, json=conflict)):
        assert response.status_code == 409
        assert "同名" in response.json()["detail"]
    assert client.get("/api/collections").json()[:2] == [first, other]
    assert client.delete(endpoint).status_code == 200
    assert client.patch(endpoint, json={"name": "过期编辑"}).status_code == 404


@pytest.mark.parametrize("bad", [
    {"name": "  "}, {"name": "x" * 61}, {"description": "x" * 201},
    {"rules": {"max_size": -1}}, {"rules": {"min_size": 2, "max_size": 1}},
    {"rules": {"modified_within_days": 0}}, {"rules": {"exts": ["../pdf"]}},
    {"rules": {"has_tags": False, "tag_names": ["项目"]}},
])
def test_invalid_drafts_are_rejected_before_persistence(client, bad):
    original = client.get("/api/collections").json()[0]
    body = {"name": "测试", **bad}
    for url in ("/api/collections", "/api/collections/preview"):
        assert client.post(url, json=body).status_code == 422
    assert client.patch(f"/api/collections/{original['id']}", json=bad).status_code == 422
    assert client.get("/api/collections").json()[0] == original


def test_preview_limits_sample_to_eight_most_recent_and_preserves_rules_on_rename(client, tmp_path):
    root = tmp_path / "recent"
    root.mkdir()
    base_ts = 1_700_000_000
    for i in range(10):
        f = root / f"doc_{i:02d}.txt"
        f.write_text(f"body {i}", encoding="utf-8")
        os.utime(f, (base_ts + i * 60, base_ts + i * 60))
    assert client.post("/api/mounts", json={"path": str(root)}).status_code == 200

    rules = {"exts": [".txt"]}
    preview = client.post("/api/collections/preview", json={"name": "预览", "rules": rules}).json()
    assert preview["total"] == 10
    assert [item["name"] for item in preview["sample"]] == [f"doc_{i:02d}.txt" for i in range(9, 1, -1)]

    created = client.post("/api/collections", json={"name": "文本集", "description": "旧说明", "rules": rules}).json()
    renamed = client.patch(f"/api/collections/{created['id']}", json={"name": "文本集-重命名", "description": "新说明"}).json()
    assert renamed["name"] == "文本集-重命名"
    assert renamed["description"] == "新说明"
    assert renamed["rules"]["exts"] == [".txt"]
    assert renamed["count"] == 10


def test_collection_rules_combine_with_temporary_filters(client, tmp_path):
    root = tmp_path / "combo"
    root.mkdir()
    (root / "small.pdf").write_bytes(b"a" * 10)
    (root / "large.pdf").write_bytes(b"b" * 200)
    (root / "large.txt").write_bytes(b"c" * 200)
    assert client.post("/api/mounts", json={"path": str(root)}).status_code == 200

    entries = {e["name"]: e["id"] for e in client.get("/api/entries").json()["items"]}
    tag = client.post("/api/tags", json={"name": "重点"}).json()
    assert client.put(f"/api/entries/{entries['large.pdf']}/tags", json={"tag_ids": [tag["id"]]}).status_code == 200

    col = client.post("/api/collections", json={
        "name": "重点PDF",
        "rules": {"exts": [".pdf"], "tag_names": ["重点"]},
    }).json()
    assert col["count"] == 1

    # Compatible temporary filter keeps the match
    ok = client.get("/api/entries", params={"collection_id": col["id"], "min_size": 100}).json()
    assert [item["name"] for item in ok["items"]] == ["large.pdf"]

    # Conflicting extension or tag state narrows the collection to zero
    assert client.get("/api/entries", params={"collection_id": col["id"], "exts": "txt"}).json()["total"] == 0
    assert client.get("/api/entries", params={"collection_id": col["id"], "max_size": 50}).json()["total"] == 0
    assert client.get("/api/entries", params={"collection_id": col["id"], "has_tags": False}).json()["total"] == 0
