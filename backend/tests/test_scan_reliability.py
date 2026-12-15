from __future__ import annotations

import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from watchdog.events import FileMovedEvent, FileOpenedEvent

from app import scanner, watcher
from app.db import SCHEMA_SQL, Database
from app.main import create_app
from app.scanner import scan_mount


@pytest.fixture
def index(tmp_path: Path):
    root = tmp_path / "source"
    root.mkdir()
    db = Database(tmp_path / "qa.db")
    mid = db.create_mount(str(root))["id"]
    return db, mid, root


def _annotate(db, mid, path):
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"important")
    scan_mount(db, mid)
    item = db.query_entries(q=path.name)[0][0]
    tag = db.create_tag("手工标签")
    db.update_entry(item["id"], starred=True, note="报销凭证")
    db.set_entry_tags(item["id"], [tag["id"]])
    return item["id"]


def _check(db, eid):
    row = db.get_entry(eid)
    assert row and row["starred"] is True and row["note"] == "报销凭证"
    assert any(t["name"] == "手工标签" and t["source"] == "manual" for t in row["tags"])
    return row


@pytest.mark.parametrize("failure", ["subtree", "stat", "hash"])
def test_partial_scan_never_discards_unseen_annotations(index, monkeypatch, failure):
    db, mid, root = index
    path = root / "private" / "a.txt"
    eid = _annotate(db, mid, path)
    previous = db.get_mount(mid)["last_scanned_at"]
    (root / "readable.txt").write_bytes(b"updated")

    original_scandir, original_stat, original_hash = os.scandir, scanner._entry_stat, scanner.compute_quick_hash

    def scandir(p):
        if failure == "subtree" and p == path.parent:
            raise PermissionError("denied")
        return original_scandir(p)

    def stat(entry):
        if failure == "stat" and entry.path == str(path):
            raise PermissionError("denied")
        return original_stat(entry)

    def quick_hash(p, size):
        return "" if failure == "hash" and p == path else original_hash(p, size)

    with monkeypatch.context() as patch:
        patch.setattr(scanner.os, "scandir", scandir)
        patch.setattr(scanner, "_entry_stat", stat)
        patch.setattr(scanner, "compute_quick_hash", quick_hash)
        partial = scan_mount(db, mid)
    assert partial["partial"] and partial["error_count"] == 1 and partial["error"]
    assert partial["removed_entries"] == 0 and partial["scanned_files"] == 1
    mount = db.get_mount(mid)
    assert mount["last_scanned_at"] == previous and mount["scan_error_count"] == 1
    assert mount["file_count"] == db.get_overview_stats()["total_files"] == 2
    assert mount["total_size"] == len(b"importantupdated")
    _check(db, eid)

    assert not scan_mount(db, mid)["partial"]
    assert db.get_mount(mid)["scan_error_count"] == 0 and not db.get_mount(mid)["scan_error"]
    _check(db, eid)
    assert path.read_bytes() == b"important"


def test_partial_project_summary_keeps_prior_size(index, monkeypatch):
    db, mid, root = index
    project = root / "code"
    nested = project / "src"
    nested.mkdir(parents=True)
    (project / "package.json").write_bytes(b"{}")
    (nested / "main.ts").write_bytes(b"hello")
    scan_mount(db, mid)
    original = os.scandir

    def fail_nested(p):
        if p == nested:
            raise PermissionError("denied")
        return original(p)

    monkeypatch.setattr(scanner.os, "scandir", fail_nested)
    assert scan_mount(db, mid)["partial"]
    row = db.query_entries()[0][0]
    assert row["size"] == 7 and row["project_file_count"] == 2


def test_missing_hidden_everywhere_and_restored_after_restart(index):
    db, mid, root = index
    path = root / "a.txt"
    eid = _annotate(db, mid, path)
    path.unlink()
    assert scan_mount(db, mid)["removed_entries"] == 1
    assert db.get_entry(eid) is None
    assert db.query_entries()[1] == db.get_overview_stats()["total_entries"] == 0
    assert db.get_largest_entries() == []
    assert not list(db.get_duplicate_candidates())
    assert all(t["count"] == 0 for t in db.list_tags())
    assert db.update_entry(eid, note="late edit") is None and db.set_entry_tags(eid, []) is None
    with db.connect() as conn:
        conn.execute("UPDATE entries SET missing_since = 1 WHERE id = ?", (eid,))
    db = Database(db.db_path)
    assert scan_mount(db, mid)["removed_entries"] == 0  # annotation survives the expiry window
    path.write_bytes(b"restored")
    scan_mount(db, mid)
    assert _check(db, eid)["size"] == len(b"restored")
    assert db.query_entries()[1] == 1
    assert db.delete_mount(mid)
    with db.connect() as conn:
        assert not conn.execute("SELECT 1 FROM entries").fetchone()


def test_manual_tag_alone_retains_row_but_unannotated_rows_expire(index):
    db, mid, root = index
    path = root / "bill.txt"
    plain = root / "plain.txt"
    plain.write_bytes(b"no edits")
    eid = _annotate(db, mid, path)
    db.update_entry(eid, starred=False, note="")
    path.unlink()
    plain.unlink()
    scan_mount(db, mid)
    with db.connect() as conn:
        conn.execute("UPDATE entries SET missing_since = 1")
    scan_mount(db, mid)
    with db.connect() as conn:
        assert [row["id"] for row in conn.execute("SELECT id FROM entries")] == [eid]
    path.write_bytes(b"restored")
    scan_mount(db, mid)
    assert any(t["name"] == "手工标签" for t in db.get_entry(eid)["tags"])


def test_ignore_and_fold_toggles_preserve_manual_metadata(index):
    db, mid, root = index
    path = root / "project" / "main.ts"
    eid = _annotate(db, mid, path)
    (path.parent / "package.json").write_bytes(b"{}")
    assert scan_mount(db, mid)["folded_projects"] == 1
    assert db.get_entry(eid) is None
    db.update_mount(mid, {"fold_projects": False, "ignore_patterns": ["*.ts"]})
    scan_mount(db, mid)
    assert db.get_entry(eid) is None
    db.update_mount(mid, {"ignore_patterns": []})
    scan_mount(db, mid)
    _check(db, eid)


def test_identity_rename_not_copy_or_hardlink(index):
    db, mid, root = index
    old = root / "old.txt"
    eid = _annotate(db, mid, old)
    if not scanner._file_key(old.stat()):
        pytest.skip("filesystem does not expose single-link file identity")
    renamed = old.rename(root / "renamed.txt")
    # An identical copy with the same mtime must not receive the annotations.
    copy = root / "copy.txt"
    copy.write_bytes(renamed.read_bytes())
    os.utime(copy, ns=(renamed.stat().st_atime_ns, renamed.stat().st_mtime_ns))
    scan_mount(db, mid)
    assert _check(db, eid)["name"] == renamed.name
    assert not db.query_entries(q="copy.txt")[0][0]["starred"]
    try:
        os.link(renamed, root / "alias.txt")
    except OSError:
        pytest.skip("hardlinks not supported")
    scan_mount(db, mid)
    renamed.unlink()
    scan_mount(db, mid)
    assert db.get_entry(eid) is None
    assert not db.query_entries(q="alias.txt")[0][0]["starred"]


def test_same_size_same_mtime_new_quick_hash_invalidates_full_hash(index):
    db, mid, root = index
    path = root / "content.txt"
    eid = _annotate(db, mid, path)
    stamp, before = path.stat(), db.get_entry(eid)
    with db.connect() as conn:
        conn.execute("UPDATE entries SET full_hash = 'old' WHERE id = ?", (eid,))
    path.write_bytes(b"different")
    os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    scan_mount(db, mid)
    after = _check(db, eid)
    assert before["size"] == after["size"] and before["mtime"] == after["mtime"]
    assert before["quick_hash"] != after["quick_hash"] and not after["full_hash"]


def test_overlap_both_orders_and_similar_sibling(tmp_path):
    parent = tmp_path / "root"
    child = parent / "sub"
    child.mkdir(parents=True)
    sibling = tmp_path / "root2"
    sibling.mkdir()
    app = create_app(tmp_path / "qa.db", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        def add(path):
            return client.post("/api/mounts", json={"path": str(path)})

        first = add(parent)
        assert first.status_code == 200 and add(sibling).status_code == 200
        assert add(child).status_code == add(child / "..").status_code == 409
        if os.name == "nt":
            assert add(str(parent).swapcase()).status_code == 409
        client.delete(f"/api/mounts/{first.json()['mount']['id']}")
        assert add(child).status_code == 200 and add(parent).status_code == 409


def test_legacy_overlapping_mounts_migration_preserves_original_owner(tmp_path):
    parent = tmp_path / "root"
    child = parent / "sub"
    child.mkdir(parents=True)
    path = child / "file.txt"
    path.write_bytes(b"unchanged")
    database = tmp_path / "legacy.db"
    with sqlite3.connect(database) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.executemany("INSERT INTO mounts(path, name, created_at) VALUES (?, ?, 0)",
                         [(str(parent), "parent"), (str(child), "child")])
        conn.execute(
            "INSERT INTO entries(mount_id,path,rel_path,parent_dir,name,starred,note,indexed_at) "
            "VALUES (1, ?, 'sub/file.txt', ?, 'file.txt', 1, 'kept', 0)", (str(path), str(child)),
        )
    db = Database(database)
    for mid in (1, 2):
        with pytest.raises(OSError, match="重叠"):
            scan_mount(db, mid)
        assert db.get_mount(mid)["scan_error_count"] == 1
    db.delete_mount(2)
    scan_mount(db, 1)
    assert db.get_entry(1)["note"] == "kept" and db.get_entry(1)["starred"]


def test_same_mount_serializes_scan_and_http_mutations(index, monkeypatch):
    db, mid, root = index
    (root / "a").write_bytes(b"a")
    entered = threading.Event()
    release = threading.Event()
    another = threading.Event()
    scan = scanner._scan_locked

    def gated(db, mount, background):
        if background:
            entered.set()
            assert release.wait(5)
        else:
            another.set()
        return scan(db, mount, background)

    monkeypatch.setattr(scanner, "_scan_locked", gated)
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(scan_mount, db, mid, background=True)
        assert entered.wait(5)
        second = executor.submit(scan_mount, db, mid)
        try:
            assert not another.wait(0.1)
        finally:
            release.set()
        assert first.result()["scanned_files"] == second.result()["scanned_files"] == 1


def _wait(condition):
    deadline = time.monotonic() + 5
    while not condition():
        if time.monotonic() > deadline:
            pytest.fail("watcher did not reach expected state")
        time.sleep(0.02)


def test_real_watcher_startup_and_atomic_save_no_read_loop(index):
    db, mid, root = index
    (root / "offline.txt").write_bytes(b"offline change")
    manager = watcher.WatcherManager(db, debounce_seconds=0.05)
    manager.start()
    try:
        _wait(lambda: db.query_entries()[1] == 1 and not manager.status()["pending_syncs"])
        handler = watcher._MountEventHandler(manager, mid, root)
        handler.on_any_event(FileOpenedEvent(str(root / "offline.txt")))
        assert not manager.status()["pending_syncs"]
        pending = root / "write.tmp"
        pending.write_bytes(b"new")
        pending.rename(root / "saved.txt")
        _wait(lambda: db.query_entries()[1] == 2 and not manager.status()["pending_syncs"])
        previous = db.get_mount(mid)["last_scan_attempt_at"]
        time.sleep(0.2)
        assert db.get_mount(mid)["last_scan_attempt_at"] == previous
        assert not manager.status()["errors"]
    finally:
        manager.stop()
    assert not manager.status()["running"] and not manager.status()["pending_syncs"]


def test_watcher_coalesces_bursts_and_reports_failure(index, monkeypatch):
    db, mid, root = index
    entered = threading.Event()
    release = threading.Event()
    calls = []

    def fake_scan(db, which, *, background):
        calls.append(which)
        if len(calls) == 1:
            entered.set()
            assert release.wait(5)
            return {}
        raise OSError("offline")

    monkeypatch.setattr(watcher, "scan_mount", fake_scan)
    manager = watcher.WatcherManager(db, debounce_seconds=0.03)
    manager.start()
    try:
        assert entered.wait(5)
        handler = watcher._MountEventHandler(manager, mid, root)
        save = FileMovedEvent(str(root / "temp.tmp"), str(root / "saved.txt"))
        for _ in range(1000):
            handler.on_any_event(save)
        assert manager.status()["pending_syncs"] == 1
        release.set()
        _wait(lambda: not manager.status()["pending_syncs"])
        assert calls == [mid, mid] and manager.status()["errors"][mid] == "offline"
        db.update_mount(mid, {"enabled": False})
        manager.sync_mounts()
        manager.schedule_rescan(mid)
        assert manager.status()["watched_mounts"] == 0 and not manager.status()["pending_syncs"]
        assert not manager.status()["errors"]
    finally:
        release.set()
        manager.stop()
