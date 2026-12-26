"""End-to-end portable annotations test. Uses real downloads and temporary mounts."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


def check(root):
    os.environ["FINDEX_DATA_DIR"] = str(root / "data")
    from app.main import create_app
    from app.scanner import scan_mount

    source = root / "旧电脑资料"
    dest = root / "工作资料"
    source.mkdir()
    for name in ["预算清单", "设计交底", "需求评审", "周会纪要", "一期验收"]:
        (source / (name + ".md")).write_text(name + " 项目内容", encoding="utf8")
    shutil.copytree(source, dest)
    (dest / "周会纪要.md").unlink()
    (dest / "一期验收.md").write_text("改过的验收要求", encoding="utf8")
    app = create_app(enable_watcher=False)
    db = app.state.db
    src = db.create_mount(str(source))["id"]
    dst = db.create_mount(str(dest))["id"]
    for mid in (src, dst):
        scan_mount(db, mid)
    ids = [e["id"] for e in db.query_entries(mount_id=src)[0]]
    db.batch_update_notes(ids, "周五前复核")
    db.batch_update_starred(ids, True)
    db.batch_update_tags(ids, [db.create_tag("待跟进")["id"]])
    target = db.query_entries(mount_id=dst, q="预算清单")[0][0]["id"]
    db.update_entry(target, note="优先保留")
    # Simulate a move between two test mounts outside the app.
    (source / "周会纪要.md").rename(dest / "周五会议记录.md")
    for mid in (src, dst):
        scan_mount(db, mid)
    moved = db.query_entries(mount_id=dst, q="周五会议记录")[0][0]["id"]
    before = {
        p: p.stat().st_mtime_ns for folder in (source, dest) for p in folder.iterdir()
    }
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    server = uvicorn.Server(
        uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False)
    )
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    out = os.environ.get("FINDEX_QA_FRAMES")

    def snap(name):
        if out:
            page.wait_for_timeout(400)
            page.screenshot(path=str(Path(out) / (name + ".png")))

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1280, "height": 850})
            page.set_default_timeout(8500)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto("http://127.0.0.1:" + str(sock.getsockname()[1]))
            button = lambda name: page.get_by_role("button", name=name, exact=True)
            button("备份与迁移").click()
            page.get_by_label("来源目录", exact=True).select_option(str(src))
            snap("transfer-backup")
            with page.expect_download() as download:
                button("下载记录包").click()
            pack = root / "qa.findexpack"
            download.value.save_as(pack)
            assert len(json.loads(pack.read_bytes())["items"]) == 5
            assert "项目内容" not in pack.read_text(encoding="utf8")
            button("从备份恢复").click()
            page.get_by_label("选择整理记录包", exact=True).set_input_files(pack)
            page.get_by_label("目标目录", exact=True).select_option(str(dst))
            button("预览恢复").click()
            button("确认恢复 3 项").wait_for()
            snap("transfer-plan")
            button("备注冲突").click()
            expect(page.locator(".at-list")).to_contain_text("预算清单")
            assert db.query_entries(mount_id=dst, starred=True)[1] == 0
            button("确认恢复 3 项").click()
            button("撤销").wait_for()
            assert db.query_entries(mount_id=dst, starred=True)[1] == 3
            assert db.get_entry(target)["note"] == "优先保留"
            button("撤销").click()
            expect(button("撤销")).to_have_count(0)
            assert db.query_entries(mount_id=dst, starred=True)[1] == 0
            button("空间分析").click()
            button("查看失联档案").click()
            page.get_by_label("搜索失联档案").fill("待跟进")
            button("查看记录").click()
            button("核对并补充").click()
            button("确认补充").wait_for()
            snap("missing-plan")
            assert not db.get_entry(moved)["starred"]
            page.set_viewport_size({"width": 390, "height": 800})
            snap("missing-phone")
            assert page.locator(".mr-content").evaluate(
                "n=>n.scrollWidth<=n.clientWidth+1"
            )
            button("确认补充").click()
            button("撤销").wait_for()
            expect(page.locator("main [data-file-primary]")).to_have_count(1)
            assert db.get_entry(moved)["note"] == "周五前复核"
            button("撤销").click()
            expect(button("撤销")).to_have_count(0)
            assert not db.get_entry(moved)["note"]
            page.set_viewport_size({"width": 1280, "height": 850})
            button("管理旧电脑资料").click()
            button("备份整理记录").click()
            button("目录间迁移").click()
            button("预览恢复").click()
            button("确认恢复 3 项").wait_for()
            page.set_viewport_size({"width": 390, "height": 800})
            snap("transfer-mobile")
            assert page.locator(".at-main").evaluate(
                "n=>n.scrollWidth<=n.clientWidth+1"
            )
            button("确认恢复 3 项").click()
            button("撤销").wait_for()
            assert db.query_entries(mount_id=dst, q="备注:复核")[1] == 2
            assert db.query_entries(mount_id=dst, q="标签:待跟进")[1] == 3
            assert not errors, errors
            browser.close()
        assert before == {
            p: p.stat().st_mtime_ns
            for folder in (source, dest)
            for p in folder.iterdir()
        }
        print(
            "PASS backup, upload, conflict preview, restore, recover missing, undo, direct merge, 390px, original timestamps"
        )
    finally:
        server.should_exit = True
        thread.join(5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="findex-transfer-") as tmp:
        check(Path(tmp))
