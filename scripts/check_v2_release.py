"""Isolated v2 interaction checks. Requires built frontend, Playwright and Chrome."""
from __future__ import annotations

import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
from zipfile import ZipFile

from PIL import Image
from playwright.sync_api import expect, sync_playwright
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))


def exercise(browser, url, db, width):
    page = browser.new_page(viewport={"width": width, "height": 840})
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
    page.on("response", lambda r: errors.append((r.url, r.status)) if r.status >= 400 else None)
    page.on("requestfailed", lambda r: errors.append((r.url, r.failure))
            if r.failure != "net::ERR_ABORTED" else None)

    def layout(stage):
        for selector in ("html", "main", "header", ".vf", ".vf-card", ".fx-panel", ".fx-scroll", ".vf-lines"):
            for el in page.locator(selector).all():
                if el.is_visible():
                    sizes = el.evaluate("el => [el.scrollWidth, el.clientWidth]")
                    assert sizes[0] <= sizes[1] + 1, (width, stage, selector, sizes)
        if out := os.environ.get("FINDEX_QA_FRAMES"):
            page.screenshot(path=str(Path(out) / f"{width}-{stage}.png"))

    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    def palette():
        page.keyboard.press("Control+k")
        box = page.get_by_role("combobox", name="搜索命令或档案")
        expect(box).to_be_focused()
        return box

    def compare(article, old, new):
        checks = article.get_by_role("checkbox")
        checks.first.check()
        checks.last.check()
        article.get_by_role("button", name="只读对比").click()
        dialog = page.get_by_role("dialog", name="只读对比")
        expect(dialog.locator(".vf-insert")).to_contain_text(new)
        expect(dialog.locator(".vf-delete")).to_contain_text(old)
        assert dialog.locator(".fx-header").evaluate("el => el.clientHeight") < 80
        colors = [dialog.locator(".vf-" + op).evaluate("el=>getComputedStyle(el).backgroundColor")
                  for op in ("insert", "delete")]
        assert len(set(colors)) == 2 and "rgba(0, 0, 0, 0)" not in colors
        layout("diff-" + old)
        button("交换顺序").click()
        expect(dialog.locator(".vf-insert")).to_contain_text(old)
        dialog.get_by_label("只看变化").check()
        expect(dialog.locator(".vf-equal")).to_have_count(0)
        page.keyboard.press("Escape")
        expect(dialog).to_have_count(0)

    page.goto(url)
    if width < 640:
        button("展开侧边栏").click()
    button("版本家族").click()
    cards = page.locator(".vf-card")
    expect(cards).to_have_count(2)
    expect(page.locator(".vf-stats b").first).to_have_text("2")
    expect(page.locator(".vf-stats b").nth(1)).to_have_text("5")
    expect(page.locator(".vf")).not_to_contain_text("IMG_")
    text = page.get_by_role("article", name="采购计划.txt")
    docx = page.get_by_role("article", name="服务协议.docx")
    expect(text.locator(".vf-member")).to_have_count(3)
    expect(text.locator('[data-current="true"]')).to_contain_text("采购计划_最终版")
    layout("families")
    page.get_by_label("搜索版本家族").fill("v2.3")
    expect(cards).to_have_count(1)
    expect(text.locator(".vf-member")).to_have_count(3)
    page.get_by_label("搜索版本家族").clear()
    expect(cards).to_have_count(2)
    compare(text, "原预算", "核准预算")
    compare(docx, "草案内容", "正式内容")
    text.get_by_role("button", name="自定义版本标记").click()
    page.get_by_label("指定当前版本").select_option(index=1)
    layout("mark")
    button("取消").click()
    original = db.query_entries()[0]
    text.get_by_role("button", name="一键标记").click()
    expect(button("撤销")).to_be_visible()
    expect(page.get_by_label("撤销剩余时间")).to_contain_text("秒")
    assert 0 < int(page.get_by_label("撤销剩余时间").inner_text().split()[0]) <= 60
    expect(text.get_by_text("当前版本", exact=True)).to_have_count(1)
    expect(text.get_by_text("历史版本", exact=True)).to_have_count(2)
    expect(text.locator('[data-current="true"] [aria-label="已星标"]')).to_have_count(1)
    layout("marked")
    if width == 1360:
        page.keyboard.press("Control+z")
    else:
        button("撤销").click()
    expect(button("撤销")).to_have_count(0)
    expect(text.get_by_text("当前版本", exact=True)).to_have_count(0)
    assert db.query_entries()[0] == original
    box = palette()
    box.fill("space")
    expect(page.get_by_role("option", name="空间分析")).to_be_visible()
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="空间分析", exact=True)).to_be_visible()
    box = palette()
    box.fill("version")
    page.keyboard.press("Enter")
    expect(text).to_be_visible()
    button("命令面板").click()
    page.keyboard.press("Escape")
    expect(page.locator(".fx-commands")).to_have_count(0)
    box = palette()
    page.keyboard.press("Control+k")
    expect(box).to_have_count(0)
    palette().fill("采购计划")
    options = page.locator('.fx-commands [role="option"]')
    expect(options).to_have_count(3)
    layout("commands")
    page.keyboard.press("ArrowDown")
    expect(options.nth(1)).to_have_attribute("aria-selected", "true")
    page.keyboard.press("ArrowUp")
    page.keyboard.press("Enter")
    look = page.get_by_role("dialog", name="快速预览：采购计划_最终版.txt")
    expect(look).to_be_visible()
    expect(look).to_contain_text("核准预算")
    layout("quicklook")
    page.keyboard.press("Escape")
    expect(page.locator(".fx-inspector")).to_contain_text("采购计划_最终版.txt")
    palette().fill("服务协议_初稿")
    page.keyboard.press("Enter")
    expect(page.get_by_role("dialog", name="快速预览：服务协议_初稿.docx")).to_be_visible()
    page.keyboard.press("Escape")
    palette().fill("theme")
    page.keyboard.press("Enter")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    palette().fill("版本家族")
    page.keyboard.press("Enter")
    expect(text).to_be_visible()
    layout("dark")
    assert not errors, errors
    page.close()
    print(f"PASS {width}px: families, text/Office diff, swap, marks, undo, commands, quick look, layout, no errors")


def check(root):
    os.environ["FINDEX_DATA_DIR"] = str(root / "data")
    from app.main import create_app
    from app.scanner import scan_mount

    source = root / "样本"
    for i, name in enumerate(("初稿", "v2.3", "最终版")):
        folder = source / ("交付" if i == 2 else "内部")
        folder.mkdir(parents=True, exist_ok=True)
        text = folder / f"采购计划_{name}.txt"
        text.write_text("项目名称\n" + ["原预算", "修订预算", "核准预算"][i] + "\n附录", encoding="utf-8")
        stamp = 1700000000 + i * 86400
        os.utime(text, (stamp, stamp))
        Image.new("RGB", (30, 20), (i * 60, 90, 30)).save(folder / f"IMG_2026122{i}.jpg")
        if i != 1:
            path = folder / f"服务协议_{name}.docx"
            with ZipFile(path, "w") as archive:
                archive.writestr("word/document.xml", '<w:document xmlns:w="urn:word"><w:body>'
                                 '<w:p><w:r><w:t>' + ("正式内容" if i else "草案内容") +
                                 '</w:t></w:r></w:p></w:body></w:document>')
            os.utime(path, (stamp, stamp))

    def timestamps():
        return {p: p.stat().st_mtime_ns for p in [source, *source.rglob("*")]}

    before = timestamps()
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
                    exercise(browser, url, db, width)
                    assert before == timestamps()
                browser.close()
            print(f"PASS {len(before)} original file and directory timestamps unchanged (ns)")
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="findex-v2-") as directory:
        check(Path(directory))
