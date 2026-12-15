from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app


def _build_sample_workspace(base: Path) -> Path:
    root = base / "workspace"
    root.mkdir(parents=True, exist_ok=True)

    # Loose files of various types
    (root / "hello.md").write_text("# Hello Findex\n零侵入文件管理测试", encoding="utf-8")
    (root / "2026_打车发票.pdf").write_bytes(b"%PDF-1.4 fake invoice bytes 1234567890")
    (root / "demo.html").write_text("<html><body>Demo</body></html>", encoding="utf-8")
    (root / "model.blend").write_bytes(b"BLENDER-v300" + b"\x00" * 1024)

    # Exact duplicates in different subfolders
    sub_a = root / "notes"
    sub_a.mkdir()
    sub_b = root / "backup"
    sub_b.mkdir()
    dup_payload = b"duplicate content block for sha256 verification" * 20
    (sub_a / "report.txt").write_bytes(dup_payload)
    (sub_b / "report_copy.txt").write_bytes(dup_payload)

    # Real PNG image for thumbnail test
    img = Image.new("RGB", (120, 80), color=(200, 90, 50))
    img.save(root / "sample_cover.png")

    # Temporary file that must be ignored
    (root / "downloading.crdownload").write_bytes(b"partial")
    (root / "~$locked.docx").write_bytes(b"lock")

    # Node project folder that MUST be folded as a single protected project unit
    node_proj = root / "my-web-app"
    node_proj.mkdir()
    (node_proj / "package.json").write_text('{"name": "my-web-app"}', encoding="utf-8")
    (node_proj / "index.ts").write_text("console.log('hi')", encoding="utf-8")
    nm = node_proj / "node_modules" / "pkg"
    nm.mkdir(parents=True)
    (nm / "junk.js").write_text("module.exports = {}", encoding="utf-8")

    # Portable app folder (.exe + .dll) that MUST be folded
    portable = root / "mini-tool"
    portable.mkdir()
    (portable / "tool.exe").write_bytes(b"MZ" + b"\x00" * 64)
    (portable / "core.dll").write_bytes(b"MZ" + b"\x00" * 32)

    return root


def test_full_zero_intrusion_lifecycle(tmp_path: Path) -> None:
    ws = _build_sample_workspace(tmp_path)
    before_files = sorted(str(p.relative_to(ws)) for p in ws.rglob("*"))

    db_file = tmp_path / "test_findex.db"
    app = create_app(db_path=db_file, enable_watcher=False)

    origin = "http://127.0.0.1:8765"
    with TestClient(app, base_url=origin, headers={"Origin": origin}) as client:
        # 1. Mount & scan
        resp = client.post(
            "/api/mounts",
            json={"path": str(ws), "name": "测试工作区", "fold_projects": True},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        mount_id = data["mount"]["id"]
        assert data["scan"]["folded_projects"] == 2  # my-web-app & mini-tool
        assert data["scan"]["scanned_files"] == 7  # excludes temp files & folded internals

        # Verify ZERO intrusion: source workspace untouched
        after_files = sorted(str(p.relative_to(ws)) for p in ws.rglob("*"))
        assert before_files == after_files

        # 2. Overview & category breakdown
        ov = client.get("/api/overview").json()
        assert ov["stats"]["total_entries"] == 9
        assert ov["stats"]["total_projects"] == 2
        assert ov["stats"]["total_files"] == 7

        # 3. Search & filter
        entries_resp = client.get("/api/entries", params={"q": "发票"}).json()
        assert entries_resp["total"] == 1
        invoice = entries_resp["items"][0]
        assert invoice["category"] == "document"
        assert any(t["name"] == "发票账单" for t in invoice["tags"])

        # 4. Star, note, manual tag persistence across re-scan
        tag_resp = client.post("/api/tags", json={"name": "重点核对", "color": "#2F7A57"}).json()
        tag_id = tag_resp["id"]
        client.patch(f"/api/entries/{invoice['id']}", json={"starred": True, "note": "报销用"})
        existing_tag_ids = [t["id"] for t in invoice["tags"]]
        client.put(
            f"/api/entries/{invoice['id']}/tags",
            json={"tag_ids": existing_tag_ids + [tag_id]},
        )

        # Trigger rescan and confirm metadata preserved
        rescan = client.post(f"/api/mounts/{mount_id}/scan")
        assert rescan.status_code == 200
        refetched = client.get(f"/api/entries/{invoice['id']}").json()
        assert refetched["starred"] is True
        assert refetched["note"] == "报销用"
        assert any(t["name"] == "重点核对" for t in refetched["tags"])

        # 5. Text preview & image thumbnail & project preview
        md_item = client.get("/api/entries", params={"q": "hello.md"}).json()["items"][0]
        prev = client.get(f"/api/entries/{md_item['id']}/preview").json()
        assert prev["kind"] == "text"
        assert "零侵入文件管理测试" in prev["content"]

        img_item = client.get("/api/entries", params={"q": "sample_cover.png"}).json()["items"][0]
        thumb = client.get(f"/api/entries/{img_item['id']}/thumbnail")
        assert thumb.status_code == 200
        assert thumb.headers["content-type"] == "image/webp"

        proj_item = client.get("/api/entries", params={"q": "my-web-app"}).json()["items"][0]
        assert proj_item["is_project"] is True
        assert proj_item["project_type"] == "node"
        proj_prev = client.get(f"/api/entries/{proj_item['id']}/preview").json()
        assert proj_prev["kind"] == "project"
        assert any(c["name"] == "package.json" for c in proj_prev["children"])

        # 6. Smart collection create & query
        col = client.post(
            "/api/collections",
            json={
                "name": "Blender 与 HTML",
                "icon": "sparkles",
                "description": "测试自定义合集",
                "rules": {"exts": [".blend", ".html"]},
            },
        ).json()
        assert col["count"] == 2
        col_entries = client.get("/api/entries", params={"collection_id": col["id"]}).json()
        assert col_entries["total"] == 2

        # 7. Health checkup: exact duplicates detection
        health = client.get("/api/health-checkup").json()
        assert health["duplicate_group_count"] == 1
        assert health["duplicate_groups"][0]["count"] == 2
        assert health["protected_project_count"] == 2

        # 8. Zero-intrusion mirror export (hardlink mode, with user file preserved on clean)
        mirror_dir = tmp_path / "mirror_view"
        mirror_dir.mkdir()
        keep_user_file = mirror_dir / "user_own_note.txt"
        keep_user_file.write_text("do not delete me", encoding="utf-8")

        exp = client.post(
            "/api/actions/export-mirror",
            json={
                "target_dir": str(mirror_dir),
                "mode": "hardlink",
                "group_by": "category",
                "clean_previous": True,
            },
        )
        assert exp.status_code == 200, exp.text
        exp_data = exp.json()
        assert exp_data["hardlinks_created"] == 7
        assert exp_data["shortcuts_created"] == 2  # 2 folded project dirs fall back to shortcuts
        assert keep_user_file.exists()

        # Re-export with clean_previous=True must clean previous links but keep user_own_note.txt
        exp2 = client.post(
            "/api/actions/export-mirror",
            json={
                "target_dir": str(mirror_dir),
                "mode": "hardlink",
                "group_by": "flat",
                "collection_id": col["id"],
                "clean_previous": True,
            },
        )
        assert exp2.status_code == 200, exp2.text
        assert exp2.json()["cleaned_previous"] == 9
        assert exp2.json()["hardlinks_created"] == 2
        assert keep_user_file.exists()

        # Final zero-intrusion assertion: source files untouched and same stat
        assert sorted(str(p.relative_to(ws)) for p in ws.rglob("*")) == before_files
        assert os.stat(ws / "demo.html").st_ino == os.stat(mirror_dir / "demo.html").st_ino
