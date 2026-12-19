from __future__ import annotations

import threading
import time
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


def _wait_job_done(client: TestClient, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get("/api/scan-jobs/current").json()["job"]
        if job and job["status"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("Background scan job did not finish within timeout")


def test_discovery_classifies_ready_mounted_covered_and_contains(client, tmp_path, monkeypatch):
    demo = tmp_path / "demo_root"
    docs = demo / "Documents"
    sub_proj = docs / "SubProj"
    pics = demo / "Pictures"
    work = demo / "Work"
    for folder in (sub_proj, pics, work):
        folder.mkdir(parents=True)
    (sub_proj / "a.pdf").write_bytes(b"%PDF-1.4")
    (pics / "img.png").write_bytes(b"png")

    monkeypatch.setenv("FINDEX_DEMO_ROOT", str(demo))

    # Mount Pictures directly, and mount SubProj inside Documents
    assert client.post("/api/mounts", json={"path": str(pics), "name": "图片库"}).status_code == 200
    assert client.post("/api/mounts", json={"path": str(sub_proj), "name": "子项目"}).status_code == 200

    res = client.get("/api/discovery/local")
    assert res.status_code == 200
    data = res.json()
    assert "Windows" in data["default_drive_ignores"]
    assert ".ssh" in data["default_drive_ignores"]

    by_label = {item["label"]: item for item in data["sources"]}
    assert by_label["Work"]["status"] == "ready"
    assert by_label["Work"]["recommended"] is True
    assert by_label["Pictures"]["status"] == "mounted"
    assert by_label["Pictures"]["conflict_mount_names"] == ["图片库"]
    assert by_label["Documents"]["status"] == "contains_mounted"
    assert by_label["Documents"]["conflict_mount_names"] == ["子项目"]


def test_batch_intake_skips_noise_and_nested_duplicates_and_scans_async(client, tmp_path):
    drive = tmp_path / "MockDrive"
    (drive / "Windows" / "System32").mkdir(parents=True)
    (drive / "Windows" / "System32" / "kernel.dll").write_bytes(b"dll")
    (drive / "AppData" / "Local").mkdir(parents=True)
    (drive / "AppData" / "Local" / "cache.dat").write_bytes(b"cache")
    (drive / ".ssh").mkdir(parents=True)
    (drive / ".ssh" / "id_rsa").write_bytes(b"secret")
    (drive / "我的方案").mkdir(parents=True)
    (drive / "我的方案" / "报价单.xlsx").write_bytes(b"xlsx")
    (drive / "我的方案" / "合同.pdf").write_bytes(b"pdf")

    extra = tmp_path / "ExtraFolder"
    extra.mkdir()
    (extra / "笔记.md").write_text("# hello", encoding="utf-8")

    # Submit both drive (as data_drive) and a nested child inside drive -> child should be auto-skipped
    res = client.post(
        "/api/discovery/intake",
        json={
            "items": [
                {"path": str(drive), "name": "模拟数据盘", "kind": "data_drive"},
                {"path": str(drive / "我的方案"), "name": "重复子目录", "kind": "user_folder"},
                {"path": str(extra), "name": "额外目录", "kind": "user_folder"},
            ],
            "fold_projects": True,
            "use_drive_noise_filter": True,
        },
    )
    assert res.status_code == 200
    started = res.json()
    assert started["total_mounts"] == 2
    assert len(started["skipped"]) == 1
    assert "模拟数据盘" in started["skipped"][0]["reason"]

    done = _wait_job_done(client)
    assert done["status"] == "completed"
    assert done["completed_mounts"] == 2
    assert done["scanned_files"] == 3

    names = {item["name"] for item in client.get("/api/entries").json()["items"]}
    assert names == {"报价单.xlsx", "合同.pdf", "笔记.md"}
    # Noise and sensitive files must NOT be indexed
    assert "kernel.dll" not in names
    assert "cache.dat" not in names
    assert "id_rsa" not in names


def test_async_scan_job_cancellation_stops_cleanly(client, tmp_path, monkeypatch):
    folder1 = tmp_path / "dir1"
    folder2 = tmp_path / "dir2"
    folder1.mkdir()
    folder2.mkdir()
    (folder1 / "a.txt").write_text("a", encoding="utf-8")
    (folder2 / "b.txt").write_text("b", encoding="utf-8")

    entered = threading.Event()
    release = threading.Event()

    from app import scan_jobs as scan_jobs_mod
    real_scan_mount = scan_jobs_mod.scan_mount

    def slow_scan(db, mount_id, **kwargs):
        cancel_event = kwargs.get("cancel_event")
        entered.set()
        # Wait until cancel_event is triggered (or safety timeout)
        if cancel_event is not None:
            cancel_event.wait(timeout=3.0)
        release.wait(timeout=0.05)
        return real_scan_mount(db, mount_id, **kwargs)

    monkeypatch.setattr(scan_jobs_mod, "scan_mount", slow_scan)

    res = client.post(
        "/api/discovery/intake",
        json={
            "items": [
                {"path": str(folder1), "name": "目录一"},
                {"path": str(folder2), "name": "目录二"},
            ],
            "fold_projects": True,
            "use_drive_noise_filter": True,
        },
    )
    assert res.status_code == 200
    job = res.json()
    assert entered.wait(timeout=3.0)

    # Concurrent intake while running must return 409
    dup = client.post(
        "/api/discovery/intake",
        json={"items": [{"path": str(tmp_path), "name": "并发冲突"}]},
    )
    assert dup.status_code == 409

    cancel_res = client.post(f"/api/scan-jobs/{job['job_id']}/cancel")
    assert cancel_res.status_code == 200

    final = _wait_job_done(client)
    assert final["status"] == "cancelled"
    assert all(m["status"] == "cancelled" for m in final["mounts"])
    # Cancelled scan leaves zero error banners on mounts
    for m in client.get("/api/mounts").json():
        assert not m["scan_error"]
