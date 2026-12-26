"""Headless Windows smoke test. Requires the frontend build and playwright (test-only)."""
from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


class Stub(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *_):
        pass

    def respond(self, body):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        assert self.path == "/v1/models"
        self.respond({"data": [{"id": "findex-demo"}]})

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        assert self.headers["Authorization"] == "Bearer example-test-value"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.calls.append(body)
        text = body["messages"][1]["content"]
        assert "13812345678" not in text and "园区" in text
        result = {"summary": "园区改造将优先完善无障碍通道，首期预算为 30 万元。",
                  "tags": [{"name": "城市更新", "confidence": .96}, {"name": "改造预算", "confidence": .85}]}
        self.respond({"choices": [{"message": {"content": json.dumps(result)}}],
                      "usage": {"prompt_tokens": 212, "completion_tokens": 76}})


def run(root):
    os.environ["FINDEX_DATA_DIR"] = str(root / "data")
    from app.main import create_app
    from app.scanner import scan_mount
    from app.mcp_server import FindexMcpServer

    vault = root / "项目资料"
    vault.mkdir()
    for name in ("园区会议纪要", "园区投标计划", "园区采购清单", "设计稿交接", "工作日志", "验收记录"):
        (vault / (name + ".txt")).write_text(
            name + "\n本周讨论园区改造，优先建设无障碍通道，首期预算 30 万元。\n联系人 13812345678", encoding="utf8")
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in vault.iterdir()}
    mock = ThreadingHTTPServer(("127.0.0.1", 0), Stub)
    threading.Thread(target=mock.serve_forever, daemon=True).start()
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = "http://127.0.0.1:" + str(sock.getsockname()[1])
    app = create_app(enable_watcher=False, runtime_url=url)
    db = app.state.db
    scan_mount(db, db.create_mount(str(vault))["id"])
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False, proxy_headers=False))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    out = os.environ.get("FINDEX_QA_FRAMES")

    def capture(name):
        page.wait_for_timeout(450)
        if out:
            page.screenshot(path=str(Path(out) / (name + ".png")))

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(device_scale_factor=2 if out else 1, viewport={"width": 1280, "height": 900})
            page.set_default_timeout(7000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("dialog", lambda dialog: dialog.accept())
            page.goto(url)
            button = lambda name: page.get_by_role("button", name=name, exact=True)
            page.get_by_text("园区会议纪要.txt", exact=True).first.wait_for()
            capture("home")
            mcp = FindexMcpServer(db_path=db.db_path, data_dir=db.db_path.parent, agent_name="Findex Demo")
            ids = [e["id"] for e in db.query_entries(q="园区")[0]]
            reply = mcp.handle_request({"jsonrpc":"2.0", "id":1, "method":"tools/call", "params":{
                "name":"findex_submit_organization_plan","arguments":{"title":"归集园区改造资料",
                "summary":"为三份项目文件追加统一标签，并建立一个自动更新的智能合集。",
                "actions":[{"type":"tag","entry_ids":ids,"tag_names":["园区改造"],"reason":"会议、投标与采购文件属于同一项目。"},
                           {"type":"collection","name":"园区改造档案","rules":{"tag_names":["园区改造"]}}]}}})
            assert not reply["result"].get("isError"), reply
            page.get_by_role("button", name="Agent / MCP，1 个待审批提案").click()
            button("一键采纳执行").wait_for()
            capture("approve")
            button("一键采纳执行").click()
            page.wait_for_timeout(600)
            page.keyboard.press("Escape")
            page.get_by_text("园区改造档案", exact=True).first.click()
            capture("collection")
            page.get_by_text("园区会议纪要.txt", exact=True).first.click()
            button("生成摘要与标签").click()
            capture("initial")
            page.get_by_role("combobox", name="服务商").select_option(label="自定义兼容 API")
            page.get_by_label("服务根地址").fill(f"http://127.0.0.1:{mock.server_port}/v1")
            page.get_by_label("模型名称").fill("findex-demo")
            page.get_by_placeholder("粘贴服务商提供的 API Key").fill("example-test-value")
            page.get_by_label("项目资料 访问权限").select_option("allow_remote")
            button("保存并检测模型").click()
            button("findex-demo").wait_for()
            capture("settings")
            button("保存设置").click()
            button("预估用量").click()
            page.locator(".ai-scroll summary").click()
            expect(page.locator(".ai-scroll pre")).to_contain_text("[已隐藏]")
            assert not Stub.calls
            capture("preview")
            button("确认分析 1 项").click()
            button("全部采纳 (2)").wait_for()
            expect(page.locator(".ai-scroll")).to_contain_text("输入 212 · 输出 76")
            capture("result")
            button("采纳 城市更新").click()
            button("忽略 改造预算").click()
            expect(page.locator(".ai-chip").last).to_contain_text("已忽略")
            assert len(Stub.calls) == 1 and db.query_entries(q="无障碍")[1] == 1
            button("关闭智能整理").click()
            page.locator(".fx-inspector").get_by_text("园区改造将优先", exact=False).wait_for()
            capture("detail")
            page.locator(".fx-inspector").get_by_role("button", name="智能整理").click()
            button("任务记录").click()
            page.locator(".ai-line").first.click()
            button("撤销本批").click()
            page.get_by_text("已撤销", exact=False).first.wait_for()
            assert db.query_entries(q="无障碍")[1] == 0
            button("模型与隐私").click()
            page.set_viewport_size({"width":390,"height":800})
            capture("mobile")
            assert page.locator(".ai-scroll").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
            assert not errors, errors
            browser.close()
        assert before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in vault.iterdir()}
        print("PASS: MCP proposal, API setup, consent, summary, tags, search, rollback, mobile, source integrity")
    finally:
        server.should_exit = True
        thread.join(timeout=4)
        mock.shutdown()
        mock.server_close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="findex-ai-") as temp:
        run(Path(temp))
