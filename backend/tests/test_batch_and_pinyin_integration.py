from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from app.actions import MANIFEST_NAME
from app.db import Database
from app.main import create_app


STAR = "/api/entries/batch/star"
TAGS = "/api/entries/batch/tags"
UNDO = "/api/entries/batch/undo"
MIRROR = "/api/actions/export-mirror"
INVOICE = "2026打车发票.txt"
REPORT = "2026汇总.txt"
OTHER = "2025机票.txt"
UNKNOWN = 999999


@pytest.fixture
def client(tmp_path: Path):
    app = create_app(db_path=tmp_path / "index.db", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as local:
        yield local


def post(client, url, **body):
    response = client.post(url, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def search(client, term=""):
    response = client.get("/api/entries", params={"q": term})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == len(data["items"])
    return {item["name"]: item for item in data["items"]}


@pytest.fixture
def indexed(client, tmp_path):
    source = tmp_path / "档案"
    source.mkdir()
    for name in (INVOICE, REPORT, OTHER):
        (source / name).write_text(name, encoding="utf-8")
    mount = post(client, "/api/mounts", path=str(source))["mount"]
    entries = search(client)
    return source, mount["id"], entries


def sources(client, entry_id):
    response = client.get(f"/api/entries/{entry_id}")
    assert response.status_code == 200, response.text
    return {tag["id"]: tag["source"] for tag in response.json()["tags"]}


@pytest.mark.parametrize("origin", [None, "https://external.invalid"])
def test_batch_writes_require_same_origin(client, indexed, origin):
    _, _, entries = indexed
    eid = entries[REPORT]["id"]
    tag = post(client, "/api/tags", name="待复核")["id"]
    for url, body in ((STAR, {"starred": True}), (TAGS, {"mode": "add", "tag_ids": [tag]})):
        request = client.build_request("POST", url, json={"entry_ids": [eid], **body})
        # Passing headers={} would leave the client's default Origin in place.
        if origin is None:
            del request.headers["Origin"]
        else:
            request.headers["Origin"] = origin
        assert client.send(request).status_code == 403
    item = search(client)[REPORT]
    assert item["starred"] is False and item["tags"] == []


def test_batch_counts_only_distinct_active_entries(client, indexed):
    source, mount_id, entries = indexed
    a, b, missing = (entries[name]["id"] for name in (INVOICE, REPORT, OTHER))
    (source / OTHER).unlink()
    post(client, f"/api/mounts/{mount_id}/scan")
    ids = [a, b, a, missing, UNKNOWN]
    tag = post(client, "/api/tags", name="本月")["id"]
    assert post(client, TAGS, entry_ids=ids, tag_ids=[tag], mode="add")["updated"] == 2
    for starred in (True, False):
        result = post(client, STAR, entry_ids=ids, starred=starred)
        assert result == {"ok": True, "updated": 2, "starred": starred}
        visible = search(client)
        assert visible.keys() == {INVOICE, REPORT}
        assert all(item["starred"] is starred for item in visible.values())
        with client.app.state.db.connect() as conn:
            row = conn.execute("SELECT * FROM entries WHERE id = ?", (missing,)).fetchone()
            assert row["missing_since"] is not None and row["starred"] == 0
            assert not conn.execute("SELECT 1 FROM entry_tags WHERE entry_id = ?", (missing,)).fetchone()
    assert post(client, STAR, entry_ids=[missing, UNKNOWN], starred=True)["updated"] == 0


def test_batch_tag_modes_preserve_provenance_and_filter_unknown_ids(client, indexed):
    _, _, entries = indexed
    a, b = entries[INVOICE]["id"], entries[REPORT]["id"]
    auto = entries[INVOICE]["tags"][0]["id"]
    x, y = (post(client, "/api/tags", name=name)["id"] for name in ("待审", "归档"))
    assert sources(client, a) == {auto: "auto"}

    def batch(mode, tags, expected_a, expected_b):
        result = post(client, TAGS, entry_ids=[a, b, a], tag_ids=tags, mode=mode)
        assert result == {"ok": True, "updated": 2, "mode": mode}
        assert sources(client, a) == expected_a
        assert sources(client, b) == expected_b
        assert sources(client, entries[OTHER]["id"]) == {}

    both = {x: "manual", y: "manual"}
    batch("add", [x, x, y, UNKNOWN], {auto: "auto", **both}, both)
    batch("remove", [UNKNOWN, y], {auto: "auto", x: "manual"}, {x: "manual"})
    batch("replace", [auto, y, UNKNOWN], {auto: "auto", y: "manual"}, {auto: "manual", y: "manual"})
    batch("replace", [], {}, {})


def test_undo_stars_restores_only_changes_once(client, indexed):
    _, _, entries = indexed
    a, b = entries[INVOICE]["id"], entries[REPORT]["id"]
    post(client, STAR, entry_ids=[a], starred=True)
    result = post(client, STAR, entry_ids=[a, b, b, UNKNOWN], starred=True, with_undo=True)
    assert (result["updated"], result["changed"]) == (2, 1)
    token = result["undo_token"]
    assert client.post(UNDO, json={"token": "wrong"}).status_code == 409
    assert post(client, UNDO, token=token) == {"ok": True, "restored": 1, "skipped": 0}
    visible = search(client)
    assert visible[INVOICE]["starred"] and not visible[REPORT]["starred"]
    assert client.post(UNDO, json={"token": token}).status_code == 409
    unchanged = post(client, STAR, entry_ids=[a], starred=True, with_undo=True)
    assert unchanged["changed"] == 0 and unchanged["undo_token"] is None


@pytest.mark.parametrize("mode", ["add", "remove", "replace", "clear"])
def test_undo_tags_preserves_sources_and_unrelated_edits(client, indexed, mode):
    _, _, entries = indexed
    a, b = entries[INVOICE]["id"], entries[REPORT]["id"]
    manual = post(client, "/api/tags", name="核验")["id"]
    post(client, TAGS, entry_ids=[b], tag_ids=[manual])
    before = [sources(client, eid) for eid in (a, b)]
    tags = [] if mode == "clear" else [manual]
    result = post(client, TAGS, entry_ids=[a, b], tag_ids=tags,
                  mode="replace" if mode == "clear" else mode, with_undo=True)
    assert result["changed"] == (2 if mode == "clear" else 1)
    assert client.patch(f"/api/entries/{a}", json={"starred": True}).is_success
    assert post(client, UNDO, token=result["undo_token"])["restored"] == result["changed"]
    assert [sources(client, eid) for eid in (a, b)] == before
    assert search(client)[INVOICE]["starred"]


def test_undo_skips_missing_and_subsequently_edited_entries(client, indexed):
    source, mount_id, entries = indexed
    a, b, c = (entries[name]["id"] for name in (INVOICE, REPORT, OTHER))
    x, y = (post(client, "/api/tags", name=name)["id"] for name in ("甲", "乙"))
    result = post(client, TAGS, entry_ids=[a, b, c], tag_ids=[x], with_undo=True)
    assert client.put(f"/api/entries/{a}/tags", json={"tag_ids": [y]}).is_success
    (source / OTHER).unlink()
    post(client, f"/api/mounts/{mount_id}/scan")
    preserved = sources(client, a)
    assert post(client, UNDO, token=result["undo_token"]) == {"ok": True, "restored": 1, "skipped": 2}
    assert sources(client, a) == preserved and sources(client, b) == {}


def test_undo_skips_a_replacement_at_the_same_path(client, indexed):
    source, mount_id, entries = indexed
    eid = entries[REPORT]["id"]
    receipt = post(client, STAR, entry_ids=[eid], starred=True, with_undo=True)
    replacement = source / "incoming.tmp"
    replacement.write_bytes(b"new file at an old path")
    replacement.replace(source / REPORT)
    post(client, f"/api/mounts/{mount_id}/scan")
    assert search(client)[REPORT]["id"] == eid
    assert post(client, UNDO, token=receipt["undo_token"]) == {"ok": True, "restored": 0, "skipped": 1}
    assert search(client)[REPORT]["starred"] is True


def test_undo_replaced_expired_and_invalid_tag_selection(client, indexed, monkeypatch):
    _, _, entries = indexed
    a = entries[INVOICE]["id"]
    old = post(client, STAR, entry_ids=[a], starred=True, with_undo=True)
    latest = post(client, TAGS, entry_ids=[a], tag_ids=[], mode="replace", with_undo=True)
    assert client.post(UNDO, json={"token": old["undo_token"]}).status_code == 409
    tag = post(client, "/api/tags", name="核验")["id"]
    invalid = dict(entry_ids=[a], tag_ids=[tag, UNKNOWN], mode="replace", with_undo=True)
    assert client.post(TAGS, json=invalid).status_code == 400
    assert sources(client, a) == {}
    monkeypatch.setattr(client.app.state.db._batch_undo, "expires", 0)
    assert client.post(UNDO, json={"token": latest["undo_token"]}).status_code == 409
    assert sources(client, a) == {}


def test_put_entry_tags_keeps_retained_auto_tag(client, indexed):
    _, _, entries = indexed
    item = entries[INVOICE]
    auto = item["tags"][0]["id"]
    manual = post(client, "/api/tags", name="核验")["id"]
    response = client.put(f"/api/entries/{item['id']}/tags", json={"tag_ids": [auto, manual]})
    assert response.status_code == 200, response.text
    assert sources(client, item["id"]) == {auto: "auto", manual: "manual"}


def test_concurrent_batch_add_keeps_both_writes(client, indexed):
    _, _, entries = indexed
    ids = [entries[name]["id"] for name in (REPORT, OTHER)]
    tags = [post(client, "/api/tags", name=name)["id"] for name in ("甲", "乙")]
    ready = Barrier(2, timeout=10)

    def add(tag):
        ready.wait()
        return post(client, TAGS, entry_ids=ids, tag_ids=[tag], mode="add")["updated"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(add, tags)) == [2, 2]
    for eid in ids:
        assert sources(client, eid) == {tag: "manual" for tag in tags}


def snapshot(folder):
    return {p.name: (p.read_bytes(), p.stat().st_mtime_ns, p.stat().st_ino) for p in folder.iterdir()}


@pytest.fixture
def selection(indexed, tmp_path):
    source, _, entries = indexed
    target = tmp_path / "镜像"
    body = {
        "target_dir": str(target), "mode": "hardlink", "group_by": "flat",
        "entry_ids": [entries[name]["id"] for name in (INVOICE, REPORT)],
        "clean_previous": True,
    }
    return source, target, body


def test_selected_mirror_preview_and_confirm(client, selection):
    source, target, body = selection
    before = snapshot(source)
    preview = post(client, MIRROR, **body, preview=True)
    assert preview["matched"] == preview["planned"] == 2
    assert preview["preview_token"] and preview["total_exported"] == 0
    assert not target.exists()
    result = post(client, MIRROR, **body, preview=False, preview_token=preview["preview_token"])
    assert result["total_exported"] == result["hardlinks_created"] == 2
    assert {p.name for p in target.iterdir()} == {INVOICE, REPORT, MANIFEST_NAME}
    for name in (INVOICE, REPORT):
        assert (target / name).samefile(source / name)
    assert snapshot(source) == before


def test_empty_selection_and_invalid_tokens_never_clean_old_mirror(client, selection, indexed):
    source, target, body = selection
    originals = snapshot(source)
    token = post(client, MIRROR, **body, preview=True)["preview_token"]
    assert post(client, MIRROR, **body, preview=False, preview_token=token)["total_exported"] == 2
    old = snapshot(target)
    fresh = post(client, MIRROR, **body, preview=True)
    assert fresh["to_clean"] == 2 and fresh["preview_token"] != token
    confirm = {**body, "preview": False, "preview_token": fresh["preview_token"]}
    for invalid in (
        {**body, "entry_ids": [], "preview": True},
        {**confirm, "entry_ids": []},
        {**confirm, "preview_token": token},  # The prior manifest has changed.
        {**confirm, "preview_token": fresh["preview_token"] + "x"},
        {**confirm, "entry_ids": [body["entry_ids"][0], indexed[2][OTHER]["id"]]},
    ):
        response = client.post(MIRROR, json=invalid)
        assert response.status_code == 400, response.text
        assert snapshot(target) == old
    assert snapshot(source) == originals


def test_pinyin_filename_tokens_tags_and_note_survive_rescan(client, indexed):
    source, mount_id, entries = indexed
    # Each decoy matches just one half of "2026 fp".
    (source / "2025发票.txt").write_bytes(b"old")
    post(client, f"/api/mounts/{mount_id}/scan")
    for term in ("dachefapiao", "dcfp", "2026 fp"):
        assert search(client, term).keys() == {INVOICE}, term
    assert search(client, "fpzd").keys() == {INVOICE, "2025发票.txt"}
    assert not search(client, "bxy")
    eid = entries[REPORT]["id"]
    response = client.patch(f"/api/entries/{eid}", json={"note": "报销用"})
    assert response.status_code == 200, response.text
    assert search(client, "bxy").keys() == {REPORT}
    post(client, f"/api/mounts/{mount_id}/scan")
    found = search(client, "bxy")
    assert found.keys() == {REPORT}
    assert found[REPORT]["id"] == eid and found[REPORT]["note"] == "报销用"
    assert client.patch(f"/api/entries/{eid}", json={"note": ""}).status_code == 200
    assert not search(client, "bxy")


def test_literal_search_and_pasted_paths_bypass_pinyin(client, tmp_path):
    source = tmp_path / "原始文件"
    folder = source / "财务! 2026"
    folder.mkdir(parents=True)
    sample = folder / "预算_50%.txt"
    for name in (sample.name, "预算A50元.txt", "预算50.txt", "yusuan50.txt"):
        (folder / name).write_bytes(b"x")
    post(client, "/api/mounts", path=str(source))
    for term in ("%", "_", "预算_50%", r"财务! 2026\预算_", str(sample), sample.as_posix()):
        assert search(client, term).keys() == {sample.name}, term
    for term in ("预算_50元", "预算A50%", "yusuan_50%", str(source / sample.name)):
        assert not search(client, term), term


def test_legacy_index_rebuilds_view_and_backfills_without_rescan(tmp_path):
    path = tmp_path / "legacy.db"
    # Freeze the old projection so ALTER TABLE alone cannot make the view pass.
    with closing(sqlite3.connect(path)) as conn:
        conn.executescript("""
            CREATE TABLE mounts (id INTEGER PRIMARY KEY, path TEXT, name TEXT, enabled INTEGER);
            INSERT INTO mounts VALUES (7, '/archive', '旧资料', 1);
            CREATE TABLE entries (
                id INTEGER PRIMARY KEY, mount_id INTEGER, path TEXT UNIQUE, rel_path TEXT,
                parent_dir TEXT, name TEXT, ext TEXT, is_project INTEGER, project_type TEXT,
                project_file_count INTEGER, category TEXT, size INTEGER, mtime REAL, ctime REAL,
                quick_hash TEXT, full_hash TEXT, starred INTEGER, note TEXT, indexed_at REAL,
                missing_since REAL, file_key TEXT
            );
            INSERT INTO entries VALUES (
                41, 7, '/archive/打车发票.txt', '打车发票.txt', '/archive', '打车发票.txt',
                '.txt', 0, '', 0, 'document', 42, 10, 11, 'quick', 'full', 1, '报销用', 12, NULL, 'key'
            );
            CREATE VIEW active_entries AS
                SELECT id, mount_id, path, rel_path, parent_dir, name, ext, is_project,
                       project_type, project_file_count, category, size, mtime, ctime,
                       quick_hash, full_hash, starred, note, indexed_at, missing_since, file_key
                FROM entries WHERE missing_since IS NULL;
        """)
        before = conn.execute("SELECT * FROM entries").fetchone()

    db = Database(db_path=path)
    with db.connect() as conn:
        for table in ("entries", "active_entries"):
            columns = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
            assert {"pinyin_full", "pinyin_abbr"} <= columns
        row = conn.execute("SELECT * FROM active_entries WHERE id = 41").fetchone()
        assert tuple(row)[:len(before)] == before
        assert "dachefapiao" in row["pinyin_full"] and "dcfp" in row["pinyin_abbr"]
    for term in ("dcfp", "bxy"):
        items, total = db.query_entries(q=term)
        assert total == 1 and items[0]["id"] == 41


def test_replace_with_only_invalid_tags_rejected_and_preserves_existing(client, indexed):
    _, _, entries = indexed
    invoice = entries[INVOICE]["id"]
    before = sources(client, invoice)
    assert before

    res_batch = client.post(
        TAGS,
        json={"entry_ids": [invoice], "tag_ids": [UNKNOWN], "mode": "replace"},
    )
    assert res_batch.status_code == 400
    assert sources(client, invoice) == before

    res_put_invalid = client.put(f"/api/entries/{invoice}/tags", json={"tag_ids": [UNKNOWN]})
    assert res_put_invalid.status_code == 400
    assert sources(client, invoice) == before

    keep_tid = next(iter(before))
    res_put_mixed = client.put(
        f"/api/entries/{invoice}/tags", json={"tag_ids": [keep_tid, UNKNOWN]}
    )
    assert res_put_mixed.status_code == 200
    assert sources(client, invoice) == {keep_tid: before[keep_tid]}
