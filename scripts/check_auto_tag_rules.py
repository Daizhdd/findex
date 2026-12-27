"""Isolated local-rule UI checks. Build frontend first. Requires Playwright and Chrome."""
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


def exercise(browser, url, db, source, width):
    page = browser.new_page(viewport={"width": width, "height": 840})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("response", lambda res: errors.append((res.url, res.status)) if res.status >= 400 else None)
    page.goto(url)
    folder = f"月报_{width}"
    tag = f"待核对 {width}"
    stats = page.locator(".ar-stats")

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def sidebar(name):
        if width < 640:
            button("展开侧边栏").click()
        button(name).click()

    def layout(stage):
        for selector in ("html", "dialog[open]", ".fx-panel", ".fx-scroll", ".ar-form",
                         ".ar-list", ".ar-matches", ".fx-footer", ".ar-line"):
            for el in page.locator(selector).all():
                if el.is_visible():
                    sizes = el.evaluate("el => [el.scrollWidth, el.clientWidth]")
                    assert sizes[0] <= sizes[1] + 1, (width, stage, selector, sizes)
        if out := os.environ.get("FINDEX_QA_FRAMES"):
            page.screenshot(path=str(Path(out) / f"{width}-{stage}.png"))

    def undo():
        expect(button("撤销")).to_be_visible()
        if width == 1360:
            page.keyboard.press("Control+z")
        else:
            button("撤销").click()
        expect(button("撤销")).to_have_count(0)
        assert db.query_entries(tag_id=tid)[1] == 0

    sidebar("自动规则")
    button("新建规则").click()
    page.get_by_label("规则名称").fill(folder)
    page.get_by_label("目标标签").select_option("0")
    page.get_by_label("新标签名称").fill(tag)
    button("创建标签").click()
    expect(page.get_by_label("新标签名称")).to_have_count(0)
    tid = next(t["id"] for t in db.list_tags() if t["name"] == tag)
    page.get_by_role("combobox", name="挂载目录").select_option(label="样本")
    page.get_by_label("子目录", exact=True).fill(folder)
    page.get_by_label("扩展名", exact=True).fill("TXT, md")
    expect(stats).to_contain_text("待补标 3")
    page.get_by_label("文件名包含").fill("报表")
    expect(stats).to_contain_text("待补标 2")
    expect(page.locator(".ar-sample")).to_have_count(2)
    assert not db.query_entries(tag_id=tid)[1]
    layout("draft")
    button("预览命中").click()
    expect(stats).to_contain_text("总命中 2")
    button("保存并补标 2").click()
    expect(button("撤销")).to_be_visible()
    assert db.query_entries(tag_id=tid)[1] == 2
    undo()

    sidebar("标签管理")
    page.locator(".tl-list").get_by_role("button", name=tag).click()
    expect(page.locator(".tl-edit")).to_contain_text("被 1 条自定义自动规则引用")
    button("删除").click()
    expect(button("预览影响")).to_be_disabled()
    button("编辑").click()
    page.get_by_label("标签名称", exact=True).fill(tag + "改")
    button("预览影响").click()
    expect(page.locator(".tl-preview")).to_contain_text("自定义自动规则 · 1 条 " + folder)
    layout("tag-impact")
    button("关闭标签管理").click()
    sidebar("自动规则")
    switch = page.get_by_role("switch", name="启用 " + folder)
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "false")
    expect(button("立即运行")).to_be_disabled()
    switch.click()
    expect(switch).to_have_attribute("aria-checked", "true")
    button("编辑").click()
    expect(stats).to_contain_text("待补标 2")
    button("保存规则").click()
    layout("list")
    button("运行全部启用规则 (1)").click()
    expect(stats).to_contain_text("已跳过 0")
    layout("confirm")
    button("确认补标 2").click()
    undo()

    new = source / folder / "报表-新增.TXT"
    new.write_bytes(b"new")
    mtime = new.stat().st_mtime_ns
    sidebar("管理样本")
    with page.expect_response("**/api/mounts/*/scan") as res:
        button("重新扫描").click()
    assert res.value.ok
    assert db.query_entries(tag_id=tid)[1] == 3
    assert new.stat().st_mtime_ns == mtime
    if width < 640:
        button("关闭侧边栏").click()
    sidebar("自动规则")
    button("立即运行").click()
    expect(stats).to_contain_text("已跳过 3")
    expect(button("确认补标 0")).to_be_disabled()
    button("返回规则列表").click()
    button("删除 " + folder).click()
    layout("delete")
    button("确认删除").click()
    expect(switch).to_have_count(0)
    assert db.query_entries(tag_id=tid)[1] == 3
    assert not errors, errors
    page.close()
    print(f"PASS {width}px: live preview, apply, undo, edit, switch, apply all, rescan, delete and layout")


def check(root):
    os.environ["FINDEX_DATA_DIR"] = str(root / "data")
    from app.main import create_app
    from app.scanner import scan_mount

    source = root / "样本"
    for width in (1360, 390):
        for name in ("/报表.txt", "/子目录/报表.md", "/其他.txt", "-旧/报表.txt"):
            p = source / (f"月报_{width}" + name)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"sample")
    original = {p: p.stat().st_mtime_ns for p in source.rglob("*") if p.is_file()}
    app = create_app(enable_watcher=False)
    db = app.state.db
    scan_mount(db, db.create_mount(str(source), sync_mode="manual")["id"])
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
                    exercise(browser, url, db, source, width)
                    assert all(p.stat().st_mtime_ns == stamp for p, stamp in original.items())
                browser.close()
            print(f"PASS {len(original)} original and 2 new file timestamps unchanged (ns)")
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="findex-auto-rules-") as directory:
        check(Path(directory))
