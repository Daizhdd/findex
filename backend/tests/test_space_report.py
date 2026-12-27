from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.db import Database
from app.main import create_app
from app.scanner import scan_mount
from app.space_report import midnight, space_report


def _query_for_bucket(db: Database, item: dict) -> tuple[int, int]:
    nav = item["nav"]
    filters = dict(item.get("filters") or {})
    kwargs = dict(filters)
    if nav["type"] == "category":
        kwargs["category"] = nav["category"]
    elif nav["type"] == "mount":
        kwargs["mount_id"] = nav["mountId"]
        kwargs["folder"] = nav.get("folder", "")
        kwargs["folder_recursive"] = nav.get("folderRecursive", True)
    elif nav["type"] == "starred":
        kwargs["starred"] = True
    items, total = db.query_entries(limit=500, **kwargs)
    return total, sum(entry["size"] for entry in items)


def test_space_report_empty_database(tmp_path: Path):
    db = Database(tmp_path / "empty.db")
    report = space_report(db, today=date(2026, 3, 15))
    assert report["total"]["count"] == 0
    assert report["total"]["bytes"] == 0
    assert report["files"]["count"] == 0
    assert report["projects"]["count"] == 0
    assert report["categories"] == []
    assert report["mounts"] == []
    assert report["extensions"] == []
    assert report["folders"] == []
    assert len(report["size"]) == 6
    assert len(report["age"]) == 5
    assert len(report["months"]) == 12
    assert report["months"][0]["label"] == "2025-04"
    assert report["months"][-1]["label"] == "2026-03"
    assert report["missing"] == {"amount": 0, "annotated": 0}
    assert report["active_mount_count"] == 0


def test_space_report_buckets_and_drilldown_exact_match(tmp_path: Path):
    db = Database(tmp_path / "space.db")
    today = date(2026, 3, 15)

    m1 = db.create_mount(str(tmp_path / "work"), "工作盘")
    m2 = db.create_mount(str(tmp_path / "media"), "素材盘")
    m_disabled = db.create_mount(str(tmp_path / "offline"), "禁用盘")
    db.update_mount(m_disabled["id"], {"enabled": False})

    tag = db.create_tag("重点", "#C85A32")

    def ts(day: date, hour: int = 12) -> float:
        return datetime.combine(day, time(hour, 0)).timestamp()

    # Build records covering every size bucket, age bucket, cross-year months,
    # case-insensitive extensions, projects, starred, tagged, missing and disabled mounts.
    m1_records = [
        {
            "path": str(tmp_path / "work" / "empty.txt"),
            "rel_path": "empty.txt",
            "parent_dir": str(tmp_path / "work"),
            "name": "empty.txt",
            "ext": ".txt",
            "is_project": False,
            "project_type": "",
            "project_file_count": 0,
            "category": "document",
            "size": 0,
            "mtime": ts(today),
            "ctime": ts(today),
            "quick_hash": "",
        },
        {
            "path": str(tmp_path / "work" / "docs" / "brief.PDF"),
            "rel_path": "docs/brief.PDF",
            "parent_dir": str(tmp_path / "work" / "docs"),
            "name": "brief.PDF",
            "ext": ".PDF",
            "is_project": False,
            "project_type": "",
            "project_file_count": 0,
            "category": "document",
            "size": 500_000,
            "mtime": ts(today - timedelta(days=10)),
            "ctime": ts(today - timedelta(days=10)),
            "quick_hash": "h1",
        },
        {
            "path": str(tmp_path / "work" / "docs" / "spec.pdf"),
            "rel_path": "docs/spec.pdf",
            "parent_dir": str(tmp_path / "work" / "docs"),
            "name": "spec.pdf",
            "ext": ".pdf",
            "is_project": False,
            "project_type": "",
            "project_file_count": 0,
            "category": "document",
            "size": 3 * 1024**2,
            "mtime": ts(today - timedelta(days=45)),
            "ctime": ts(today - timedelta(days=45)),
            "quick_hash": "h2",
        },
        {
            "path": str(tmp_path / "work" / "app-repo"),
            "rel_path": "app-repo",
            "parent_dir": str(tmp_path / "work"),
            "name": "app-repo",
            "ext": "",
            "is_project": True,
            "project_type": "git",
            "project_file_count": 24,
            "category": "project",
            "size": 25 * 1024**2,
            "mtime": ts(today - timedelta(days=180)),
            "ctime": ts(today - timedelta(days=180)),
            "quick_hash": "",
        },
    ]
    m2_records = [
        {
            "path": str(tmp_path / "media" / "clips" / "promo.mp4"),
            "rel_path": "clips/promo.mp4",
            "parent_dir": str(tmp_path / "media" / "clips"),
            "name": "promo.mp4",
            "ext": ".mp4",
            "is_project": False,
            "project_type": "",
            "project_file_count": 0,
            "category": "video",
            "size": 250 * 1024**2,
            "mtime": ts(date(2025, 11, 20)),
            "ctime": ts(date(2025, 11, 20)),
            "quick_hash": "h3",
        },
        {
            "path": str(tmp_path / "media" / "clips" / "raw.MP4"),
            "rel_path": "clips/raw.MP4",
            "parent_dir": str(tmp_path / "media" / "clips"),
            "name": "raw.MP4",
            "ext": ".MP4",
            "is_project": False,
            "project_type": "",
            "project_file_count": 0,
            "category": "video",
            "size": 2 * 1024**3,
            "mtime": ts(date(2024, 1, 5)),
            "ctime": ts(date(2024, 1, 5)),
            "quick_hash": "h4",
        },
    ]
    disabled_records = [
        {
            "path": str(tmp_path / "offline" / "ignored.zip"),
            "rel_path": "ignored.zip",
            "parent_dir": str(tmp_path / "offline"),
            "name": "ignored.zip",
            "ext": ".zip",
            "is_project": False,
            "project_type": "",
            "project_file_count": 0,
            "category": "archive",
            "size": 5 * 1024**3,
            "mtime": ts(today),
            "ctime": ts(today),
            "quick_hash": "h5",
        }
    ]

    db.upsert_entries_for_mount(m1["id"], m1_records)
    db.upsert_entries_for_mount(m2["id"], m2_records)
    db.upsert_entries_for_mount(m_disabled["id"], disabled_records)

    entries, _ = db.query_entries(limit=50)
    by_name = {item["name"]: item for item in entries}
    db.update_entry(by_name["promo.mp4"]["id"], starred=True, note="成片")
    db.set_entry_tags(by_name["brief.PDF"]["id"], [tag["id"]])
    db.set_entry_tags(by_name["promo.mp4"]["id"], [tag["id"]])

    # Add two missing entries in mount 1 (one annotated, one unannotated)
    with db.connect() as conn:
        now_ts = ts(today)
        conn.execute(
            """
            INSERT INTO entries (
                mount_id, path, rel_path, parent_dir, name, ext, is_project,
                project_type, project_file_count, category, size, mtime, ctime,
                starred, note, indexed_at, missing_since
            ) VALUES
                (?, ?, 'gone1.txt', ?, 'gone1.txt', '.txt', 0, '', 0, 'document', 100, ?, ?, 0, '', ?, ?),
                (?, ?, 'gone2.txt', ?, 'gone2.txt', '.txt', 0, '', 0, 'document', 200, ?, ?, 1, '已归档', ?, ?)
            """,
            (
                m1["id"], str(tmp_path / "work" / "gone1.txt"), str(tmp_path / "work"), now_ts, now_ts, now_ts, now_ts,
                m1["id"], str(tmp_path / "work" / "gone2.txt"), str(tmp_path / "work"), now_ts, now_ts, now_ts, now_ts,
            ),
        )

    report = space_report(db, today=today)
    expected_total_bytes = sum(r["size"] for r in m1_records + m2_records)
    assert report["total"]["count"] == 6
    assert report["total"]["bytes"] == expected_total_bytes
    assert report["files"]["count"] == 5
    assert report["projects"]["count"] == 1
    assert report["projects"]["bytes"] == 25 * 1024**2
    assert report["active_mount_count"] == 2
    assert report["missing"] == {"amount": 2, "annotated": 1}

    # Verify sums across every partition match total exactly
    for key in ("categories", "mounts", "size", "age"):
        assert sum(item["count"] for item in report[key]) == report["total"]["count"]
        assert sum(item["bytes"] for item in report[key]) == report["total"]["bytes"]

    # Categories & mounts should be sorted by bytes descending
    assert [c["key"] for c in report["categories"]] == ["video", "project", "document"]
    assert [m["label"] for m in report["mounts"]] == ["素材盘", "工作盘"]

    # Case-insensitive extensions merged and sorted by bytes descending
    assert [e["ext"] for e in report["extensions"]] == [".mp4", ".pdf", ".txt"]
    assert report["extensions"][0]["count"] == 2
    assert report["extensions"][0]["bytes"] == 2 * 1024**3 + 250 * 1024**2

    # Top folders
    assert report["folders"][0]["folder"] == "clips"
    assert report["folders"][0]["mount_name"] == "素材盘"
    assert report["folders"][0]["count"] == 2

    # Every clickable bucket must match db.query_entries() identically
    buckets_to_verify = [
        report["total"],
        report["projects"],
        report["large"],
        report["untagged"],
        report["starred"],
        *report["categories"],
        *report["mounts"],
        *report["folders"],
        *report["size"],
        *report["age"],
        *report["months"],
        *(e for e in report["extensions"] if e["clickable"]),
    ]
    for item in buckets_to_verify:
        q_count, q_bytes = _query_for_bucket(db, item)
        assert (q_count, q_bytes) == (item["count"], item["bytes"]), f"Mismatch for {item}"


def test_space_report_http_endpoint_without_disk_scan(tmp_path: Path):
    vault = tmp_path / "vault"
    (vault / "reports").mkdir(parents=True)
    f = vault / "reports" / "q1.md"
    f.write_text("# Q1 Report\n" * 40, encoding="utf-8")

    db = Database(tmp_path / "api.db")
    mount = db.create_mount(str(vault), "资料库")
    scan_mount(db, mount["id"])

    # Remove file from disk without rescanning: space-report reads only the index.
    os.remove(f)

    app = create_app(db_path=tmp_path / "api.db", enable_watcher=False)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        res = client.get("/api/space-report")
        assert res.status_code == 200
        body = res.json()
        assert body["total"]["count"] == 1
        assert body["total"]["bytes"] > 0
        assert body["extensions"][0]["ext"] == ".md"
        assert body["folders"][0]["folder"] == "reports"
