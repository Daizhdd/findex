from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import actions
from app.main import create_app

URL = "/api/actions/export-mirror"


@pytest.fixture
def workspace(tmp_path):
    source = tmp_path / "source"
    for sub in ("a", "b"):
        (source / sub).mkdir(parents=True)
        (source / sub / "report.txt").write_text(sub)
    (source / "other.txt").write_text("other")
    app = create_app(db_path=tmp_path / "db.sqlite", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        assert client.post("/api/mounts", json={"path": str(source)}).status_code == 200
        yield client, source, tmp_path / "mirror"


def test_filtered_preview_and_confirmation(workspace):
    client, source, root = workspace
    tag_id = client.post("/api/tags", json={"name": "手动"}).json()["id"]
    entries = client.get("/api/entries").json()["items"]
    for entry in entries:
        if entry["name"] != "other.txt":
            client.put(f"/api/entries/{entry['id']}/tags", json={"tag_ids": [tag_id]})
        if Path(entry["path"]).parent != source / "b":
            client.patch(f"/api/entries/{entry['id']}", json={"starred": True})

    filters = {"q": "txt", "starred": True, "tag_id": tag_id}
    expected = client.get("/api/entries", params=filters).json()["total"]
    body = {**filters, "target_dir": str(root), "group_by": "flat", "mode": "hardlink"}
    preview = client.post(URL, json={**body, "preview": True}).json()
    assert preview["matched"] == expected == preview["planned"] == 1
    assert not root.exists()
    assert client.post(URL, json={**body, "preview_token": "stale"}).status_code == 400
    assert not root.exists()
    result = client.post(URL, json={**body, "preview_token": preview["preview_token"]}).json()
    assert result["total_exported"] == 1
    assert (root / "report.txt").samefile(source / "a" / "report.txt")
    assert not (root / "other.txt").exists()


def test_advanced_filter_preview_tracks_notes_and_selection(workspace):
    client, source, root = workspace
    entries = client.get("/api/entries").json()["items"]
    by_path = {Path(e["path"]): e["id"] for e in entries}
    a = by_path[source / "a" / "report.txt"]
    b = by_path[source / "b" / "report.txt"]
    client.patch(f"/api/entries/{a}", json={"note": "核对"})
    body = {"target_dir": str(root), "mode": "hardlink", "group_by": "flat",
            "exts": "TXT", "max_size": 1, "has_note": True, "has_tags": False}
    preview = client.post(URL, json={**body, "preview": True}).json()
    assert preview["matched"] == 1 and not root.exists()
    client.patch(f"/api/entries/{b}", json={"note": "新增"})
    assert client.post(URL, json={**body, "preview_token": preview["preview_token"]}).status_code == 400
    assert not root.exists()
    body["entry_ids"] = [by_path[source / "other.txt"]]
    selected = client.post(URL, json={**body, "preview": True}).json()
    result = client.post(URL, json={**body, "preview_token": selected["preview_token"]}).json()
    assert result["total_exported"] == 1
    assert (root / "other.txt").samefile(source / "other.txt")


def test_shortcut_batch_collision_and_user_files(workspace):
    client, source, root = workspace
    root.mkdir()
    empty = root / "user folder"
    empty.mkdir()
    body = {"target_dir": str(root), "group_by": "flat", "q": "report"}
    assert client.post(URL, json=body).json()["shortcuts_created"] == 2
    files = [p for p in root.iterdir() if p.name != actions.MANIFEST_NAME and p != empty]
    assert len(files) == 2
    if os.name != "nt":
        assert {p.read_text() for p in files} == {"a", "b"}
        assert all(p.is_symlink() for p in files)
    # Replacement at a once-managed path is the user's, not Findex's.
    files[0].unlink()
    files[0].write_text("mine")
    repeat = client.post(URL, json=body).json()
    assert repeat["cleaned_previous"] == 1
    assert repeat["preserved"] == 1
    assert files[0].read_text() == "mine"
    assert empty.is_dir()
    assert (source / "a" / "report.txt").read_text() == "a"
    assert not list(root.glob(".findex-stage-*"))


def test_root_alias_and_invalid_categories_rejected_before_preview(workspace):
    client, source, root = workspace
    # Keep the original path non-root, but resolve it to the drive/filesystem root.
    alias = Path(source.anchor) / source.parts[1] / ".."
    response = client.post(URL, json={"target_dir": str(alias), "preview": True})
    assert response.status_code == 400 and "根目录" in response.json()["detail"]
    for category in ("", "unknown"):
        response = client.post(URL, json={"target_dir": str(root), "category": category, "preview": True})
        assert response.status_code == 400 and "不支持的分类" in response.json()["detail"]
    assert not root.exists()


def test_invalid_filters_overlap_and_limit_do_not_clean(workspace, monkeypatch):
    client, source, root = workspace
    body = {"target_dir": str(root), "group_by": "flat", "mode": "hardlink"}
    assert client.post(URL, json=body).json()["total_exported"] == 3
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    for invalid in ({"collection_id": 99999}, {"tag_id": 99999}, {"q": "missing"}, {"category": "missing"}):
        assert client.post(URL, json={**body, **invalid}).status_code == 400
    for folder in (source, source.parent, source / "nested"):
        assert client.post(URL, json={**body, "target_dir": str(folder)}).status_code == 400
    assert not (source / "nested").exists()
    monkeypatch.setattr(actions, "MIRROR_LIMIT", 2)
    limited = client.post(URL, json=body)
    assert limited.status_code == 400 and "最多导出 2 项" in limited.json()["detail"]
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before


def test_untrusted_manifest_and_missing_original_preserved(workspace):
    client, source, root = workspace
    body = {"target_dir": str(root), "group_by": "flat", "mode": "hardlink"}
    assert client.post(URL, json=body).json()["hardlinks_created"] == 3
    (source / "other.txt").unlink()
    assert client.post(URL, json=body).status_code == 400
    result = client.post(URL, json={**body, "q": "report"}).json()
    assert result["preserved"] == 1
    survivor = root / "other.txt"
    assert survivor.read_text() == "other"
    manifest = root / actions.MANIFEST_NAME
    manifest.write_text(json.dumps({"created_files": ["other.txt"]}))
    assert client.post(URL, json=body).status_code == 400
    assert survivor.read_text() == "other"


def test_failed_batch_and_publish_restore_old_view(workspace, monkeypatch):
    client, source, root = workspace
    body = {"target_dir": str(root), "group_by": "flat", "mode": "hardlink"}
    assert client.post(URL, json=body).json()["hardlinks_created"] == 3
    before = {p.name: p.read_bytes() for p in root.iterdir()}

    def failed_batch(pairs):
        assert pairs
        raise OSError("simulated missing shortcut service")

    with monkeypatch.context() as patch:
        patch.setattr(actions, "_create_windows_shortcuts", failed_batch)
        assert client.post(URL, json={**body, "mode": "shortcut"}).status_code == 500
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before

    place = actions._place_new

    def fail_second_publish(item, dest):
        if item.name == "new-1.lnk":
            raise OSError("simulated publish error")
        place(item, dest)

    with monkeypatch.context() as patch:
        patch.setattr(actions, "_place_new", fail_second_publish)
        assert client.post(URL, json=body).status_code == 500
    assert {p.name: p.read_bytes() for p in root.iterdir()} == before
    assert client.post(URL, json=body).json()["cleaned_previous"] == 3
    assert (source / "other.txt").read_text() == "other"


@pytest.mark.skipif(os.name == "nt", reason="creating directory symlinks requires Windows developer mode")
def test_group_directory_link_rejected(workspace):
    client, source, root = workspace
    root.mkdir()
    (root / "文档资料").symlink_to(source, target_is_directory=True)
    response = client.post(URL, json={"target_dir": str(root)})
    assert response.status_code == 400
    assert not (source / "report.txt").exists()
    assert not (root / actions.MANIFEST_NAME).exists()
