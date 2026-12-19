from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import Database
from app.main import create_app
from app.watcher import WatcherManager


@pytest.fixture
def client(tmp_path: Path):
    app = create_app(db_path=tmp_path / "index.db", enable_watcher=False)
    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as c:
        yield c


def test_fts5_search_chinese_english_pinyin_updates_and_short_fallback(client, tmp_path):
    root = tmp_path / "docs"
    sub = root / "财务汇总"
    sub.mkdir(parents=True)
    (sub / "2026年度财务报表_invoice.xlsx").write_bytes(b"xlsx")
    (sub / "会议纪要.pdf").write_bytes(b"pdf")

    assert client.get("/api/health").json()["fts5"] is True
    mount_res = client.post("/api/mounts", json={"path": str(root), "name": "资料"}).json()
    mount_id = mount_res["mount"]["id"]

    # 3+ char Chinese, English, and Pinyin queries all hit via FTS5 trigram
    for q in ("财务报", "invoice", "cwbb", "niandu"):
        items = client.get("/api/entries", params={"q": q}).json()["items"]
        assert [e["name"] for e in items] == ["2026年度财务报表_invoice.xlsx"], f"failed for {q}"

    # Path substring via FTS5 matches both files inside 财务汇总/
    path_items = client.get("/api/entries", params={"q": "财务汇"}).json()["items"]
    assert {e["name"] for e in path_items} == {"2026年度财务报表_invoice.xlsx", "会议纪要.pdf"}

    # 2-char short Chinese query falls back smoothly to LIKE
    short_items = client.get("/api/entries", params={"q": "纪要"}).json()["items"]
    assert [e["name"] for e in short_items] == ["会议纪要.pdf"]

    # Updating note syncs FTS5 via trigger immediately
    pdf_id = short_items[0]["id"]
    assert client.patch(f"/api/entries/{pdf_id}", json={"note": "已加急复核归档"}).status_code == 200
    by_note = client.get("/api/entries", params={"q": "加急复核"}).json()["items"]
    assert [e["id"] for e in by_note] == [pdf_id]
    by_note_py = client.get("/api/entries", params={"q": "jjfh"}).json()["items"]
    assert [e["id"] for e in by_note_py] == [pdf_id]

    # Deleting mount cleans FTS5 via ON DELETE CASCADE trigger without stale matches
    assert client.delete(f"/api/mounts/{mount_id}").status_code == 200
    assert client.get("/api/entries", params={"q": "加急复核"}).json()["total"] == 0


def test_fts5_legacy_db_auto_rebuilds_and_handles_20k_rows_fast(tmp_path):
    db_path = tmp_path / "legacy.db"
    db = Database(db_path=db_path)
    assert db.fts5_enabled is True

    root = tmp_path / "bulk"
    root.mkdir()
    mount = db.create_mount(str(root), name="大盘")
    now = time.time()

    # Insert 20,000 synthetic rows directly, then simulate a legacy DB missing entries_fts
    rows = [
        (
            mount["id"],
            str(root / f"dir_{i // 100}" / f"file_{i:05d}.txt"),
            f"dir_{i // 100}/file_{i:05d}.txt",
            str(root / f"dir_{i // 100}"),
            f"file_{i:05d}.txt" if i != 13579 else "火星基地预算方案_MarsPlan.xlsx",
            ".txt" if i != 13579 else ".xlsx",
            0, "", 0, "document", 1024 + i, now - i, now - i, "", "", 0, "",
            f"file_{i:05d}" if i != 13579 else "huoxingjidiyusuanfangan marsplan",
            f"f{i:05d}" if i != 13579 else "hxjdysfa mp",
            now, "",
        )
        for i in range(20_000)
    ]
    with db.connect() as conn:
        conn.execute("DROP TRIGGER IF EXISTS entries_fts_ai")
        conn.execute("DROP TRIGGER IF EXISTS entries_fts_ad")
        conn.execute("DROP TRIGGER IF EXISTS entries_fts_au")
        conn.execute("DROP TABLE IF EXISTS entries_fts")
        conn.executemany(
            """
            INSERT INTO entries (
                mount_id, path, rel_path, parent_dir, name, ext,
                is_project, project_type, project_file_count, category,
                size, mtime, ctime, quick_hash, full_hash, starred, note,
                pinyin_full, pinyin_abbr, indexed_at, file_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

    # Re-opening Database must automatically create and rebuild entries_fts for all 20k legacy rows
    reopened = Database(db_path=db_path)
    assert reopened.fts5_enabled is True

    t0 = time.perf_counter()
    items, total = reopened.query_entries(q="火星基地预算")
    elapsed_ms = (time.perf_counter() - t0) * 1000
    assert total == 1
    assert items[0]["name"] == "火星基地预算方案_MarsPlan.xlsx"
    assert elapsed_ms < 500, f"FTS5 query over 20k rows took too long: {elapsed_ms:.1f}ms"

    py_items, py_total = reopened.query_entries(q="hxjdysfa")
    assert py_total == 1
    assert py_items[0]["name"] == "火星基地预算方案_MarsPlan.xlsx"


def test_sync_modes_watcher_scheduling_and_api_hot_switch(tmp_path):
    db = Database(db_path=tmp_path / "sync.db")
    rt_dir = tmp_path / "rt"
    iv_dir = tmp_path / "iv"
    mn_dir = tmp_path / "mn"
    for d in (rt_dir, iv_dir, mn_dir):
        d.mkdir()
    (iv_dir / "initial.txt").write_text("hi", encoding="utf-8")

    m_rt = db.create_mount(str(rt_dir), name="实时目录", sync_mode="realtime")
    m_iv = db.create_mount(str(iv_dir), name="定时大盘", sync_mode="interval", sync_interval_minutes=5)
    m_mn = db.create_mount(str(mn_dir), name="手动归档", sync_mode="manual")

    # Pretend interval mount was scanned 10 minutes ago so it is immediately due
    with db.connect() as conn:
        conn.execute(
            "UPDATE mounts SET last_scanned_at = ?, last_scan_attempt_at = ? WHERE id = ?",
            (time.time() - 600, time.time() - 600, m_iv["id"]),
        )

    watcher = WatcherManager(db=db, debounce_seconds=0.1, interval_check_seconds=0.1)
    watcher.start()
    try:
        st = watcher.status()
        assert st["watched_mounts"] == 1
        assert st["interval_mounts"] == 1
        assert st["manual_mounts"] == 1

        # Wait for due interval mount to auto-sync in background
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            items, total = db.query_entries(mount_id=m_iv["id"])
            if total == 1 and items[0]["name"] == "initial.txt":
                break
            time.sleep(0.05)
        else:
            raise AssertionError("Due interval mount did not auto-sync")

        # Hot-switch manual mount to realtime and realtime mount to manual
        db.update_mount(m_rt["id"], {"sync_mode": "manual"})
        db.update_mount(m_mn["id"], {"sync_mode": "realtime"})
        watcher.sync_mounts()
        st2 = watcher.status()
        assert st2["watched_mounts"] == 1
        assert st2["manual_mounts"] == 1
        assert st2["interval_mounts"] == 1
    finally:
        watcher.stop()


def test_intake_sets_drive_sync_mode_and_mount_patch_validates(client, tmp_path):
    user_dir = tmp_path / "Docs"
    drive_dir = tmp_path / "DataDrive"
    user_dir.mkdir()
    drive_dir.mkdir()
    (user_dir / "a.txt").write_text("a", encoding="utf-8")
    (drive_dir / "b.txt").write_text("b", encoding="utf-8")

    res = client.post(
        "/api/discovery/intake",
        json={
            "items": [
                {"path": str(user_dir), "name": "文档", "kind": "user_folder"},
                {"path": str(drive_dir), "name": "数据盘", "kind": "data_drive"},
            ],
            "fold_projects": True,
            "use_drive_noise_filter": True,
            "drive_sync_mode": "interval",
            "drive_sync_interval_minutes": 60,
        },
    )
    assert res.status_code == 200

    # Wait for intake job to finish
    for _ in range(100):
        job = client.get("/api/scan-jobs/current").json()["job"]
        if job and job["status"] != "running":
            break
        time.sleep(0.05)

    mounts = {m["name"]: m for m in client.get("/api/mounts").json()}
    assert mounts["文档"]["sync_mode"] == "realtime"
    assert mounts["数据盘"]["sync_mode"] == "interval"
    assert mounts["数据盘"]["sync_interval_minutes"] == 60

    # Hot-switch via PATCH
    patched = client.patch(
        f"/api/mounts/{mounts['数据盘']['id']}",
        json={"sync_mode": "manual"},
    )
    assert patched.status_code == 200
    assert patched.json()["sync_mode"] == "manual"

    # Out-of-range interval must be rejected with 422
    bad = client.patch(
        f"/api/mounts/{mounts['数据盘']['id']}",
        json={"sync_mode": "interval", "sync_interval_minutes": 2},
    )
    assert bad.status_code == 422
