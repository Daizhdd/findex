"""Isolated browser acceptance check for scoped search and cross-page batches."""
from __future__ import annotations

import os
from pathlib import Path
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

    source = root / "项目档案"
    source.mkdir()
    for i in range(206):
        (source / f"资料{i:03}.txt").write_text(f"第 {i} 期 · 海岸工程招标说明", encoding="utf8")
    (source / "另一份材料.md").write_text("年终考核", encoding="utf8")
    original = {p.name: p.stat().st_mtime_ns for p in source.iterdir()}
    app = create_app(enable_watcher=False)
    db = app.state.db
    mid = db.create_mount(str(source))["id"]
    scan_mount(db, mid)
    sock = socket.socket()
    sock.bind(("127.0.0.1",0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False))
    thread = threading.Thread(target=lambda:server.run(sockets=[sock]),daemon=True)
    thread.start()
    out = os.environ.get("FINDEX_QA_FRAMES")

    def snap(name):
        if out:
            page.wait_for_timeout(300)
            page.screenshot(path=str(Path(out)/(name+".png")))

    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(channel="chrome", headless=True)
            page=browser.new_page(viewport={"width":1280, "height":850})
            page.set_default_timeout(8500)
            errors=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("dialog",lambda d:d.accept())
            page.goto(url)
            button=lambda name:page.get_by_role("button",name=name,exact=True)
            button("搜索工具").click()
            button("正文索引").click()
            button("建立索引").click()
            button("确认建立").click()
            expect(page.locator(".st-body")).to_contain_text("可搜索 207", timeout=30000)
            snap("index")
            button("搜索正文").click()
            page.get_by_label("搜索关键词").fill("海岸工程")
            page.get_by_label("搜索名称").fill("在建工程")
            snap("tools")
            button("保存搜索").click()
            page.locator(".st-open").first.click()
            expect(page.locator("main mark")).to_have_count(200)
            button("清除搜索").click()
            expect(page.locator("main mark")).to_have_count(0)
            button("在建工程").click()
            expect(page.locator("main mark")).to_have_count(200)
            snap("hits")
            page.locator("[data-file-primary]").first.click(modifiers=["Control"])
            button("全选全部 206 项").click()
            page.get_by_text("含未加载的 6 项",exact=True).wait_for()
            snap("selected")
            button("批量备注").click()
            page.get_by_label("备注内容",exact=True).fill("统一登记")
            button("预览变更").click()
            button("确认追加 206 项").wait_for()
            snap("notes")
            button("确认追加 206 项").click()
            button("撤销").wait_for()
            assert db.query_entries(q="备注:统一登记")[1]==206
            button("撤销").click()
            expect(button("撤销")).to_have_count(0)
            assert db.query_entries(q="备注:统一登记")[1]==0
            button("搜索工具").click()
            page.get_by_role("dialog", name="搜索工具").get_by_role("button", name="常用搜索").click()
            button("删除搜索 在建工程").click()
            expect(page.locator(".st-open")).to_have_count(0)
            button("正文索引").click()
            button("清除摘录").click()
            expect(page.locator(".st-body")).to_contain_text("待处理 207")
            assert not db.query_entries(q="正文:海岸工程")[1]
            page.set_viewport_size({"width":390,"height":800})
            snap("mobile-index")
            for name in ("搜索范围","常用搜索","正文索引"):
                button(name).click()
                assert page.locator(".st-body").evaluate("n=>n.scrollWidth<=n.clientWidth+1")
            button("关闭搜索工具").click()
            snap("mobile-search")
            button("更多操作").click()
            expect(button("智能整理")).to_be_visible()
            page.keyboard.press("Escape")
            assert page.locator("header").first.evaluate("n=>n.scrollWidth<=n.clientWidth+1")
            assert not errors, errors
            browser.close()
        assert original=={p.name:p.stat().st_mtime_ns for p in source.iterdir()}
        print("PASS local index, saved scopes, result highlights, 206 selections, notes, undo, clear, mobile")
    finally:
        server.should_exit=True
        thread.join(timeout=5)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="findex-search-qa-") as folder:
        check(Path(folder))
