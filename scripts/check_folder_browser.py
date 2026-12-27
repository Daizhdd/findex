"""Run after the frontend build with Playwright and Chrome available."""
from __future__ import annotations

import csv
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading

from playwright.sync_api import expect, sync_playwright
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


def exercise(browser, url, db, root, width):
    page = browser.new_page(viewport={"width": width, "height": 840})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda res: errors.append((res.url, res.status)) if res.status >= 400 else None)
    page.goto(url)
    files = page.locator("[data-file-primary]")
    navigator = page.get_by_role("region", name="目录导航")
    trail = navigator.get_by_role("navigation", name="目录路径")
    saved = f"合同预算 {width}"

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def sidebar(name):
        if width < 640:
            button("展开侧边栏").click()
        button(name).click()

    def layout(name):
        for area in ("html", "header", "main", '[aria-label="目录导航"]', '[role="toolbar"]', '[role="dialog"]'):
            for el in page.locator(area).all():
                if el.is_visible():
                    sizes = el.evaluate("el => [el.scrollWidth, el.clientWidth]")
                    assert sizes[0] <= sizes[1] + 1, (width, name, area, sizes)
        if out := os.environ.get("FINDEX_QA_FRAMES"):
            page.screenshot(path=str(Path(out) / f"{width}-{name}.png"))

    def at(folder, recursive, count):
        expect(trail.locator('[aria-current="page"]')).to_have_text(folder)
        expect(button("含子目录" if recursive else "仅当前层")).to_have_attribute("aria-pressed", "true")
        expect(files).to_have_count(min(count, 200))
        expect(page.locator("header").first.get_by_role("status")).to_contain_text(f"{count} 项")

    sidebar("空间分析")
    report = page.get_by_role("heading", name="一级目录占用 Top 10").locator("xpath=../..")
    expect(report.get_by_text("（根目录）", exact=True)).to_be_visible()
    layout("space")
    report.get_by_text("（根目录）", exact=True).click()
    at("资料盘", False, 1)
    expect(files.first).to_contain_text("根目录文件.txt")
    layout("root")
    sidebar("空间分析")
    report.get_by_text("docs", exact=True).click()
    at("docs", True, 212)
    expect(navigator.get_by_text("合同_%!", exact=True)).to_be_visible()
    layout("docs")
    navigator.get_by_text("更多子目录", exact=False).click()
    expect(navigator.get_by_text("收起", exact=True)).to_be_visible()
    button("仅当前层").click()
    at("docs", False, 1)
    expect(files.first).to_contain_text("本层.txt")
    navigator.get_by_text("合同_%!", exact=True).click()
    at("合同_%!", False, 203)
    button("含子目录").click()
    at("合同_%!", True, 204)
    navigator.get_by_text("2026 年", exact=True).click()
    at("2026 年", True, 1)
    expect(files.first).to_contain_text("预算深层.txt")
    layout("deep")
    trail.get_by_text("合同_%!", exact=True).click()
    at("合同_%!", True, 204)
    button("仅当前层").click()
    button("高级筛选").click()
    page.get_by_label("扩展名", exact=True).fill("txt")
    button("应用筛选").click()
    at("合同_%!", False, 202)
    button("搜索工具").click()
    page.get_by_label("搜索关键词").fill("文件名:预算")
    page.get_by_label("搜索名称").fill(saved)
    button("保存搜索").click()
    expect(page.locator(".st-open").first).to_contain_text("合同_%!")
    button("关闭搜索工具").click()
    button("清除全部筛选条件").click()
    button("挂载根目录").click()
    at("资料盘", False, 1)
    button("含子目录").click()
    at("资料盘", True, 214)
    sidebar(saved)
    at("合同_%!", False, 202)
    expect(page.get_by_label("已应用筛选条件")).to_contain_text("txt")
    expect(page.locator("header input").first).to_have_value("文件名:预算")
    layout("restored")
    button("导出档案清单").click()
    with page.expect_download() as download:
        button("下载清单").click()
    with download.value.path().open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    expected = {f"docs/合同_%!/预算{i:03}.txt" for i in range(202)}
    assert {row["相对路径"] for row in rows} == expected
    if width < 640:
        button("更多操作").click()
    button("导出镜像").click()
    target = root / "mirror"
    page.get_by_label("镜像输出目录").fill(str(target))
    with page.expect_response("**/api/actions/export-mirror") as response:
        button("预览导出").click()
    assert response.value.json()["matched"] == 202 and not target.exists()
    button("关闭镜像导出").click()
    files.first.click(modifiers=["Control"])
    button("全选全部 202 项").click()
    expect(page.get_by_text("含未加载的 2 项", exact=True)).to_be_visible()
    layout("batch")
    button("批量备注").click()
    page.get_by_label("备注内容", exact=True).fill("核对完毕")
    button("预览变更").click()
    button("确认追加 202 项").click()
    button("撤销").wait_for()
    assert {e["rel_path"] for e in db.query_entries(q="备注:核对完毕", limit=500)[0]} == expected
    button("撤销").click()
    expect(button("撤销")).to_have_count(0)
    assert db.query_entries(q="备注:核对完毕")[1] == 0
    assert not errors, errors
    page.close()
    print(f"PASS {width}px: top folder, direct root, navigation, filters, saved scope, CSV, mirror, batch & undo")


def check(root):
    os.environ["FINDEX_DATA_DIR"] = str(root / "data")
    from app.main import create_app
    from app.scanner import scan_mount

    source = root / "资料盘"
    names = ["根目录文件.txt", "docs-2026/预算.txt", "docs/本层.txt", "docs/合同_%!/预算.md",
             "docs/合同_%!/2026 年/预算深层.txt"]
    names.extend(f"docs/合同_%!/预算{i:03}.txt" for i in range(202))
    names.extend(f"docs/归档{i}/资料.txt" for i in range(7))
    for name in names:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(name.encode("utf8"))

    def timestamps():
        return {p.relative_to(source): p.stat().st_mtime_ns for p in source.rglob("*")}

    before = timestamps()
    app = create_app(enable_watcher=False)
    db = app.state.db
    scan_mount(db, db.create_mount(str(source))["id"])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True)
                for width in (1360, 390):
                    exercise(browser, url, db, root, width)
                    assert timestamps() == before
                browser.close()
            print(f"PASS {len(names)} files and all subdirectories unchanged at nanosecond precision")
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="findex-folders-") as directory:
        check(Path(directory))
