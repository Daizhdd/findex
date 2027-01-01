from __future__ import annotations

import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.agent_service import MCP_TOOLS_CATALOG, execute_mcp_tool
from app.local_access import INTERNAL_TOKEN_HEADER
from app.mcp_server import FindexMcpServer
from app.runtime_state import clear_runtime_info, read_live_runtime_info, write_runtime_info
from app.scanner import scan_mount

ORIGIN = "http://127.0.0.1:8765"
SAME_ORIGIN = {"Origin": ORIGIN}


def _create_minimal_docx(path: Path, text: str) -> None:
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body>"
        "</w:document>"
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("word/document.xml", doc_xml)


@pytest.fixture()
def workspace(tmp_path: Path):
    src = tmp_path / "vault"
    src.mkdir()
    (src / "notes.md").write_text("# 季度计划\n重点推进 MCP Agent 零侵入整理。\n", encoding="utf-8")
    (src / "dup_a.txt").write_text("identical duplicate payload 1234567890" * 20, encoding="utf-8")
    (src / "dup_b.txt").write_text("identical duplicate payload 1234567890" * 20, encoding="utf-8")
    _create_minimal_docx(src / "contract.docx", "2026 年度项目合作协议正文摘要")

    with zipfile.ZipFile(src / "bundle.zip", "w") as zf:
        zf.writestr("docs/spec.txt", "hello spec")
        zf.writestr("src/index.ts", "export const ok = true;")

    img = Image.new("RGB", (120, 80), color=(200, 90, 50))
    img.save(src / "banner.png")

    proj = src / "demo_repo"
    (proj / ".git").mkdir(parents=True)
    (proj / "README.md").write_text("# Demo Repo\n这是一个被折叠保护的示例工程。\n", encoding="utf-8")
    (proj / "package.json").write_text('{"name":"demo-repo","version":"1.0.0"}', encoding="utf-8")

    db_path = tmp_path / "data" / "findex.db"
    app = main.create_app(db_path=db_path, enable_watcher=False)
    db = app.state.db
    mount = db.create_mount(str(src), name="测试资料库", fold_projects=True)
    scan_mount(db, mount["id"])
    with TestClient(app, base_url=ORIGIN) as client:
        yield {
            "tmp_path": tmp_path,
            "src": src,
            "db_path": db_path,
            "app": app,
            "db": db,
            "mount": mount,
            "client": client,
        }


def test_agent_status_and_overview_summary(workspace) -> None:
    client: TestClient = workspace["client"]
    ov = client.get("/api/overview").json()
    assert "agent_summary" in ov
    assert ov["agent_summary"]["pending_proposals"] == 0

    status = client.get("/api/agent/status").json()
    assert status["server_name"] == "findex"
    assert status["server_version"] == "2.0.0"
    assert len(status["tools"]) == len(MCP_TOOLS_CATALOG) == 21
    assert all(t["level"] in {"L1", "L2", "L3"} for t in status["tools"])
    assert "mcpServers" in status["client_configs"]["mcp_json"]
    assert "claude mcp add" in status["client_configs"]["claude_code_cli"]


def test_v2_l1_families_and_local_rules(workspace):
    db, mid = workspace["db"], workspace["mount"]["id"]
    (workspace["src"] / "notes_v2.md").write_text("new")
    scan_mount(db, mid)
    tag = db.create_tag("资料核对")
    rule = workspace["client"].post("/api/auto-tag-rules", headers=SAME_ORIGIN, json={
        "name": "文档", "tag_id": tag["id"], "enabled": False, "rules": {"exts": [".md"]},
    }).json()
    server = FindexMcpServer(db_path=db.db_path, data_dir=db.db_path.parent, enable_live_proxy=False)
    before = db.query_entries()[0], db.list_activities()
    names = {"findex_get_version_families", "findex_list_auto_tag_rules"}
    specs = [t for t in MCP_TOOLS_CATALOG if t["name"] in names]
    assert len(specs) == 2 and all(t["level"] == "L1" and t["annotations"]["readOnlyHint"] for t in specs)
    result = server.call_tool("findex_get_version_families", {"mount_id": mid, "q": "notes", "limit": 1})
    assert result["total"] == 1 and result["total_files"] == 2
    family = result["items"][0]
    assert family["stem"] == "notes" and family["members"][0]["is_latest"]
    assert all("note" not in e and "path" not in e for e in family["members"])
    rules = server.call_tool("findex_list_auto_tag_rules", {})
    assert rules["total"] == 1
    item = rules["rules"][0]
    assert item["id"] == rule["id"] and not item["enabled"] and item["tag_name"] == tag["name"]
    assert before == (db.query_entries()[0], db.list_activities())


def test_internal_token_security_boundary(workspace) -> None:
    client: TestClient = workspace["client"]
    token: str = workspace["app"].state.internal_token

    # Browser same-origin without internal token must NOT access internal MCP proxy.
    r_no_token = client.post(
        "/api/agent/mcp-call",
        json={"tool_name": "findex_get_overview", "arguments": {}},
        headers=SAME_ORIGIN,
    )
    assert r_no_token.status_code == 403

    # Wrong token is rejected even without Origin.
    r_bad = client.post(
        "/api/agent/mcp-call",
        json={"tool_name": "findex_get_overview", "arguments": {}},
        headers={INTERNAL_TOKEN_HEADER: "wrong-token"},
    )
    assert r_bad.status_code == 403

    # Valid internal token + hostile Origin must still be rejected.
    r_cross = client.post(
        "/api/agent/mcp-call",
        json={"tool_name": "findex_get_overview", "arguments": {}},
        headers={INTERNAL_TOKEN_HEADER: token, "Origin": "https://evil.invalid"},
    )
    assert r_cross.status_code == 403

    # Valid internal token on loopback without Origin succeeds.
    r_ok = client.post(
        "/api/agent/mcp-call",
        json={"tool_name": "findex_get_overview", "arguments": {}},
        headers={INTERNAL_TOKEN_HEADER: token},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["ok"] is True
    assert r_ok.json()["result"]["stats"]["total_entries"] >= 6


def test_l1_read_only_previews_and_zero_intrusion(workspace) -> None:
    db = workspace["db"]
    src: Path = workspace["src"]
    before_files = {p.name: p.read_bytes() for p in src.iterdir() if p.is_file()}

    search_res = execute_mcp_tool(db, "findex_search_entries", {"limit": 50})
    by_name = {it["name"]: it["id"] for it in search_res["items"]}
    assert {"notes.md", "contract.docx", "bundle.zip", "banner.png", "demo_repo"} <= set(by_name)

    detail = execute_mcp_tool(db, "findex_get_entry_detail", {"entry_id": by_name["notes.md"]})
    assert detail["name"] == "notes.md" and detail["mount_id"] == workspace["mount"]["id"]

    md_prev = execute_mcp_tool(db, "findex_read_file_preview", {"entry_id": by_name["notes.md"], "max_chars": 500})
    assert md_prev["kind"] == "text"
    assert "季度计划" in md_prev["content"]

    docx_prev = execute_mcp_tool(db, "findex_read_file_preview", {"entry_id": by_name["contract.docx"]})
    assert docx_prev["kind"] == "office"
    assert "合作协议" in docx_prev["content"]

    zip_prev = execute_mcp_tool(db, "findex_read_file_preview", {"entry_id": by_name["bundle.zip"]})
    assert zip_prev["kind"] == "zip"
    assert "docs/spec.txt" in zip_prev["members"]

    img_prev = execute_mcp_tool(db, "findex_read_file_preview", {"entry_id": by_name["banner.png"]})
    assert img_prev["kind"] == "image"
    assert img_prev["width"] == 120 and img_prev["height"] == 80

    proj_prev = execute_mcp_tool(db, "findex_read_file_preview", {"entry_id": by_name["demo_repo"]})
    assert proj_prev["kind"] == "project"
    assert "README.md" in proj_prev["manifests"]
    assert "package.json" in proj_prev["manifests"]

    dups = execute_mcp_tool(db, "findex_get_duplicates", {"full": True})
    assert dups["group_count"] == 1
    assert dups["groups"][0]["count"] == 2

    # Ensure disabled mount entries cannot be read through MCP preview.
    db.update_mount(workspace["mount"]["id"], {"enabled": False})
    with pytest.raises(PermissionError):
        execute_mcp_tool(db, "findex_read_file_preview", {"entry_id": by_name["notes.md"]})
    db.update_mount(workspace["mount"]["id"], {"enabled": True})

    # Verify zero intrusion: every original file is byte-for-byte untouched.
    after_files = {p.name: p.read_bytes() for p in src.iterdir() if p.is_file()}
    assert after_files == before_files


def test_mcp_large_files_and_health_summary(workspace) -> None:
    server = FindexMcpServer(db_path=workspace["db_path"], enable_live_proxy=False)
    files = [p for p in workspace["src"].iterdir() if p.is_file()]
    sizes = sorted((p.stat().st_size for p in files), reverse=True)
    largest = server.call_tool("findex_get_large_files", {"limit": 2})["items"]
    assert [item["size"] for item in largest] == sizes[:2]
    assert all(not item["is_project"] for item in largest)

    health = server.call_tool("findex_get_health_summary", {"full": True})
    assert health["duplicate_group_count"] == 1
    assert health["total_wasted_size"] == (workspace["src"] / "dup_a.txt").stat().st_size
    assert [item["size"] for item in health["largest_files"]] == sizes
    assert health["protected_project_count"] == 1
    assert health["protected_projects_sample"][0]["name"] == "demo_repo"


def test_mcp_tag_reuse_and_batch_star_undo(workspace) -> None:
    server = FindexMcpServer(db_path=workspace["db_path"], enable_live_proxy=False)
    tag = server.call_tool("findex_create_tag", {"name": "待归档", "color": "#123456"})
    reused = server.call_tool("findex_create_tag", {"name": "待归档"})
    assert reused["id"] == tag["id"] and reused["color"] == "#123456"
    tags = server.call_tool("findex_list_tags", {})["tags"]
    assert [t["id"] for t in tags if t["name"] == "待归档"] == [tag["id"]]

    entries = server.call_tool("findex_search_entries", {"q": "dup_"})["items"]
    ids = [entry["id"] for entry in entries]
    assert len(ids) == 2 and not any(entry["starred"] for entry in entries)
    result = server.call_tool("findex_batch_star", {"entry_ids": ids, "starred": True})
    assert result["changed"] == 2 and result["undo_token"]
    assert all(workspace["db"].get_entry(i)["starred"] for i in ids)
    undo = server.call_tool("findex_undo_last_batch", {"token": result["undo_token"]})
    assert undo["restored"] == 2 and undo["skipped"] == 0
    assert not any(workspace["db"].get_entry(i)["starred"] for i in ids)


def test_l2_batch_organize_and_undo_with_live_revision(workspace) -> None:
    db = workspace["db"]
    hub = workspace["app"].state.event_hub
    client: TestClient = workspace["client"]

    items = execute_mcp_tool(db, "findex_search_entries", {"limit": 50})["items"]
    by_name = {it["name"]: it["id"] for it in items}
    note_id = by_name["notes.md"]
    doc_id = by_name["contract.docx"]

    rev0 = hub.revision
    tag_res = execute_mcp_tool(
        db,
        "findex_batch_tag",
        {"entry_ids": [note_id, doc_id], "tag_names": ["重点档案", "Q4"], "mode": "add"},
        event_hub=hub,
    )
    assert tag_res["updated"] == 2
    assert tag_res["undo_token"]
    assert hub.revision == rev0 + 1
    assert {"重点档案", "Q4"} <= {t["name"] for t in db.get_entry(note_id)["tags"]}

    # Undo tag batch
    undo_res = execute_mcp_tool(
        db, "findex_undo_last_batch", {"token": tag_res["undo_token"]}, event_hub=hub
    )
    assert undo_res["restored"] == 2
    assert not ({"重点档案", "Q4"} & {t["name"] for t in db.get_entry(note_id)["tags"]})

    # Batch notes + FTS/pinyin searchability + append + undo
    n1 = execute_mcp_tool(
        db,
        "findex_batch_note",
        {"entry_ids": [note_id], "note": "核心蓝图文档", "mode": "replace"},
        event_hub=hub,
    )
    assert db.get_entry(note_id)["note"] == "核心蓝图文档"
    found, _ = db.query_entries(q="核心蓝图")
    assert any(x["id"] == note_id for x in found)

    n2 = execute_mcp_tool(
        db,
        "findex_batch_note",
        {"entry_ids": [note_id], "note": "已由 Agent 审阅", "mode": "append"},
        event_hub=hub,
    )
    assert "核心蓝图文档" in db.get_entry(note_id)["note"]
    assert "已由 Agent 审阅" in db.get_entry(note_id)["note"]

    # Undo append restores exact previous note
    execute_mcp_tool(db, "findex_undo_last_batch", {"token": n2["undo_token"]}, event_hub=hub)
    assert db.get_entry(note_id)["note"] == "核心蓝图文档"
    assert n1["updated"] == 1

    # Create + idempotent update collection
    c1 = execute_mcp_tool(
        db,
        "findex_create_or_update_collection",
        {
            "name": "Agent 精选文档",
            "icon": "sparkles",
            "description": "自动归类的 Markdown 与 Word",
            "rules": {"exts": ["md", "docx"]},
        },
        event_hub=hub,
    )
    assert c1["count"] == 2
    c2 = execute_mcp_tool(
        db,
        "findex_create_or_update_collection",
        {
            "name": "Agent 精选文档",
            "icon": "sparkles",
            "description": "仅 Markdown",
            "rules": {"exts": ["md"]},
        },
        event_hub=hub,
    )
    assert c2["id"] == c1["id"]
    assert c2["count"] == 1
    collections = execute_mcp_tool(db, "findex_list_collections", {})["collections"]
    matching = [c for c in collections if c["name"] == c1["name"]]
    assert len(matching) == 1 and matching[0]["id"] == c1["id"]
    assert matching[0]["count"] == 1 and matching[0]["description"] == "仅 Markdown"

    # Mirror preview must NEVER write files to disk even if caller passes preview=False
    mirror_dir = workspace["tmp_path"] / "mirror_out"
    prev = execute_mcp_tool(
        db,
        "findex_preview_mirror_export",
        {"target_dir": str(mirror_dir), "entry_ids": [note_id], "preview": False},
    )
    assert prev["preview"] is True
    assert prev["planned"] == 1
    assert not mirror_dir.exists()

    logs = client.get("/api/agent/logs").json()["items"]
    assert len(logs) >= 5


def test_l3_proposal_apply_revert_and_reject_lifecycle(workspace) -> None:
    db = workspace["db"]
    hub = workspace["app"].state.event_hub
    client: TestClient = workspace["client"]
    src: Path = workspace["src"]

    items = execute_mcp_tool(db, "findex_search_entries", {"limit": 50})["items"]
    by_name = {it["name"]: it["id"] for it in items}
    note_id = by_name["notes.md"]
    dup_a = by_name["dup_a.txt"]
    dup_b = by_name["dup_b.txt"]

    proposal = execute_mcp_tool(
        db,
        "findex_submit_organization_plan",
        {
            "title": "自动整理测试资料库",
            "summary": "为笔记打标写摘要、建合集并标记重复副本待复核",
            "agent_name": "Codex Astra",
            "actions": [
                {"type": "tag", "entry_ids": [note_id], "tag_names": ["策略"], "mode": "add", "reason": "计划文档"},
                {"type": "note", "entry_ids": [note_id], "note": "AI 总结：MCP 季度路线", "mode": "replace"},
                {"type": "star", "entry_ids": [note_id], "starred": True},
                {
                    "type": "collection",
                    "name": "策略合集",
                    "description": "带策略标签的文件",
                    "rules": {"tag_names": ["策略"]},
                },
                {"type": "review_duplicates", "entry_ids": [dup_b], "reason": "与 dup_a.txt 完全重复"},
            ],
        },
        event_hub=hub,
    )
    assert proposal["status"] == "pending"
    assert client.get("/api/agent/proposals").json()["pending_count"] == 1
    pending = execute_mcp_tool(db, "findex_list_proposals", {"status": "pending"})
    assert pending["pending_count"] == 1
    assert [p["id"] for p in pending["items"]] == [proposal["id"]]
    assert not db.get_entry(note_id)["starred"]

    # Apply proposal
    applied_resp = client.post(f"/api/agent/proposals/{proposal['id']}/apply", headers=SAME_ORIGIN)
    assert applied_resp.status_code == 200
    applied_data = applied_resp.json()
    assert applied_data["proposal"]["status"] == "applied"
    assert applied_data["result"]["applied_actions"] == 5
    assert "策略合集" in applied_data["result"]["created_collections"]

    entry_after = db.get_entry(note_id)
    assert entry_after["starred"] is True or entry_after["starred"] == 1
    assert entry_after["note"] == "AI 总结：MCP 季度路线"
    assert "策略" in {t["name"] for t in entry_after["tags"]}
    assert "待复核副本" in {t["name"] for t in db.get_entry(dup_b)["tags"]}
    # Original duplicate file must STILL exist untouched!
    assert (src / "dup_a.txt").exists() and (src / "dup_b.txt").exists()

    # Revert proposal restores everything cleanly
    revert_resp = client.post(f"/api/agent/proposals/{proposal['id']}/revert", headers=SAME_ORIGIN)
    assert revert_resp.status_code == 200
    revert_data = revert_resp.json()
    assert revert_data["proposal"]["status"] == "reverted"
    assert revert_data["restored_entries"] == 2
    assert revert_data["removed_collections"] == 1

    entry_reverted = db.get_entry(note_id)
    assert not entry_reverted["starred"]
    assert entry_reverted["note"] == ""
    assert "策略" not in {t["name"] for t in entry_reverted["tags"]}
    assert "待复核副本" not in {t["name"] for t in db.get_entry(dup_b)["tags"]}
    assert all(c["name"] != "策略合集" for c in db.list_collections())

    # Submit another proposal and reject it
    p2 = client.post(
        "/api/agent/proposals",
        json={
            "title": "待驳回提案",
            "summary": "测试驳回流程",
            "actions": [{"type": "star", "entry_ids": [dup_a], "starred": True}],
        },
        headers=SAME_ORIGIN,
    ).json()
    rej = client.post(
        f"/api/agent/proposals/{p2['id']}/reject",
        json={"reason": "暂时不需要"},
        headers=SAME_ORIGIN,
    )
    assert rej.status_code == 200
    assert rej.json()["proposal"]["status"] == "rejected"
    assert rej.json()["proposal"]["applied_result"]["rejected_reason"] == "暂时不需要"
    rejected = execute_mcp_tool(db, "findex_list_proposals", {"status": "rejected"})
    assert rejected["pending_count"] == 0
    assert [p["id"] for p in rejected["items"]] == [p2["id"]]

    # Re-applying a rejected proposal returns 409
    assert client.post(f"/api/agent/proposals/{p2['id']}/apply", headers=SAME_ORIGIN).status_code == 409


def test_mcp_tool_annotations(workspace) -> None:
    server = FindexMcpServer(db_path=workspace["db_path"], enable_live_proxy=False)
    response = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = response["result"]["tools"]
    overwrite = {
        "findex_batch_tag", "findex_batch_note", "findex_batch_star",
        "findex_create_or_update_collection", "findex_undo_last_batch",
    }
    writes = overwrite | {"findex_create_tag", "findex_submit_organization_plan"}
    repeatable_writes = {"findex_create_tag", "findex_create_or_update_collection"}
    assert {t["name"] for t in tools} == {t["name"] for t in MCP_TOOLS_CATALOG}
    for tool in tools:
        name, hints = tool["name"], tool["annotations"]
        assert hints["readOnlyHint"] is (name not in writes), name
        assert hints["destructiveHint"] is (name in overwrite), name
        assert hints["idempotentHint"] is (name not in writes or name in repeatable_writes), name
        assert hints["openWorldHint"] is (name == "findex_preview_mirror_export"), name


def test_mcp_stdio_jsonrpc_protocol_and_subprocess(workspace) -> None:
    db_path: Path = workspace["db_path"]

    # 1. In-process stdio frame test
    server = FindexMcpServer(db_path=db_path, enable_live_proxy=False)
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "clientInfo": {"name": "TestClient"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 4, "method": "resources/list"},
        {"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {"uri": "findex://guide"}},
        {"jsonrpc": "2.0", "id": 6, "method": "prompts/list"},
        {"jsonrpc": "2.0", "id": 7, "method": "prompts/get", "params": {"name": "organize-folder", "arguments": {"focus": "测试资料库"}}},
        {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "findex_get_overview", "arguments": {}}},
    ]
    in_buf = io.BytesIO("\n".join(json.dumps(r) for r in requests).encode("utf-8") + b"\n")
    out_buf = io.BytesIO()
    assert server.serve_stdio(in_buf, out_buf) == 0

    responses = [json.loads(line) for line in out_buf.getvalue().decode("utf-8").splitlines() if line.strip()]
    # Notification produces no response -> 8 responses total.
    assert [r["id"] for r in responses] == [1, 2, 3, 4, 5, 6, 7, 8]
    assert responses[0]["result"]["serverInfo"]["name"] == "findex"
    assert len(responses[2]["result"]["tools"]) == len(MCP_TOOLS_CATALOG)
    assert "零侵入" in responses[4]["result"]["contents"][0]["text"]
    assert "测试资料库" in responses[6]["result"]["messages"][0]["content"]["text"]
    overview_payload = json.loads(responses[7]["result"]["content"][0]["text"])
    assert overview_payload["stats"]["total_entries"] >= 6

    # 2. Real subprocess execution via `python -m app.mcp_server --db ...`
    backend_dir = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-m", "app.mcp_server", "--db", str(db_path), "--no-live-proxy"],
        cwd=str(backend_dir),
        input=(
            json.dumps({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
            + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "findex_list_mounts", "arguments": {}}})
            + "\n"
        ).encode("utf-8"),
        capture_output=True,
        timeout=20,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", errors="replace")
    sub_resps = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines() if line.strip()]
    assert len(sub_resps) == 2
    assert sub_resps[0]["result"]["protocolVersion"] == "2024-11-05"
    mounts_data = json.loads(sub_resps[1]["result"]["content"][0]["text"])
    assert mounts_data["mounts"][0]["name"] == "测试资料库"


def test_runtime_info_lifecycle(tmp_path: Path) -> None:
    data_dir = tmp_path / "rt"
    db_path = data_dir / "findex.db"
    write_runtime_info(url="http://127.0.0.1:9999", token="tok-123", db_path=db_path, data_dir=data_dir)
    # Second overwrite must also succeed under restricted owner-only Windows ACLs.
    write_runtime_info(url="http://127.0.0.1:9998", token="tok-456", db_path=db_path, data_dir=data_dir)
    info = read_live_runtime_info(expected_db_path=db_path, data_dir=data_dir)
    assert info is not None
    assert info["url"] == "http://127.0.0.1:9998"
    assert info["token"] == "tok-456"
    # Mismatched DB path must NOT hijack another isolated DB
    assert read_live_runtime_info(expected_db_path=tmp_path / "other.db", data_dir=data_dir) is None
    clear_runtime_info(data_dir=data_dir, pid=info["pid"])
    assert not (data_dir / "runtime.json").exists()
    assert read_live_runtime_info(expected_db_path=db_path, data_dir=data_dir) is None


def test_mcp_live_proxy_to_running_uvicorn(tmp_path: Path) -> None:
    import socket
    import threading
    import time
    import urllib.request
    import uvicorn

    src = tmp_path / "vault"
    src.mkdir()
    (src / "demo.md").write_text("# Live Sync Test\n", encoding="utf-8")

    db_path = tmp_path / "data" / "findex.db"
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.listen(16)
    base_url = f"http://127.0.0.1:{port}"

    app = main.create_app(db_path=db_path, enable_watcher=False, runtime_url=base_url)
    mount = app.state.db.create_mount(str(src), name="实时测试")
    scan_mount(app.state.db, mount["id"])
    entry_id = app.state.db.query_entries(limit=10)[0][0]["id"]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_config=None, access_log=False)
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    t = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    t.start()
    try:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"{base_url}/api/health", timeout=1.0) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.05)

        rev_before = app.state.event_hub.revision
        mcp = FindexMcpServer(db_path=db_path, data_dir=db_path.parent, enable_live_proxy=True)
        res = mcp.call_tool("findex_batch_tag", {"entry_ids": [entry_id], "tag_names": ["实时同步"], "mode": "add"})
        assert res["updated"] == 1
        # Live proxy must have routed through FastAPI and bumped the in-memory SSE revision!
        assert app.state.event_hub.revision == rev_before + 1
    finally:
        server.should_exit = True
        t.join(timeout=5.0)
        sock.close()
        assert read_live_runtime_info(expected_db_path=db_path, data_dir=db_path.parent) is None


# ---------- Security & Consistency Regression Tests (Review H1-H5, M1-M8, L2-L3) ----------


def test_h2_runtime_json_excluded_and_token_scoped(tmp_path: Path) -> None:
    # Mount the parent folder containing data/runtime.json; scanner must NEVER index runtime.json.
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    db_path = data_dir / "findex.db"
    (tmp_path / "normal.txt").write_text("hello", encoding="utf-8")
    write_runtime_info(url="http://127.0.0.1:8765", token="secret-tok", db_path=db_path, data_dir=data_dir)

    app = main.create_app(db_path=db_path, enable_watcher=False)
    db = app.state.db
    mount = db.create_mount(str(tmp_path), name="含数据目录", fold_projects=False)
    scan_mount(db, mount["id"])

    items, _ = db.query_entries(q="runtime.json")
    assert items == []

    # Internal token must ONLY bypass same-origin check on /api/agent/mcp-call, NOT arbitrary endpoints.
    token = app.state.internal_token
    with TestClient(app, base_url=ORIGIN) as client:
        r_tags = client.post(
            "/api/tags",
            json={"name": "should_fail"},
            headers={INTERNAL_TOKEN_HEADER: token},
        )
        assert r_tags.status_code == 403
        r_mcp = client.post(
            "/api/agent/mcp-call",
            json={"tool_name": "findex_get_overview", "arguments": {}},
            headers={INTERNAL_TOKEN_HEADER: token},
        )
        assert r_mcp.status_code == 200


def test_h5_rejects_non_loopback_runtime_url(tmp_path: Path) -> None:
    from app.runtime_state import validate_loopback_url

    assert validate_loopback_url("http://127.0.0.1:8765") == "http://127.0.0.1:8765"
    assert validate_loopback_url("http://localhost:8765/") == "http://localhost:8765"
    assert validate_loopback_url("http://[::1]:8765") == "http://[::1]:8765"
    for bad in (
        "https://127.0.0.1:8765",
        "http://evil.example:8765",
        "http://user:pass@127.0.0.1:8765",
        "http://127.0.0.1:8765/extra",
        "http://127.0.0.1:8765?x=1",
        "http://127.0.0.1",
    ):
        assert validate_loopback_url(bad) is None


def test_h3_m2_m4_field_level_revert_and_identity_protection(workspace) -> None:
    db = workspace["db"]
    client: TestClient = workspace["client"]
    src: Path = workspace["src"]

    items = execute_mcp_tool(db, "findex_search_entries", {"limit": 50})["items"]
    by_name = {it["name"]: it["id"] for it in items}
    note_id = by_name["notes.md"]
    dup_a = by_name["dup_a.txt"]

    # 1. Apply star-only proposal, then manually edit note & tags -> revert MUST keep manual note & tags!
    p_star = execute_mcp_tool(
        db,
        "findex_submit_organization_plan",
        {
            "title": "仅星标提案",
            "actions": [{"type": "star", "entry_ids": [note_id], "starred": True}],
        },
    )
    assert client.post(f"/api/agent/proposals/{p_star['id']}/apply", headers=SAME_ORIGIN).status_code == 200
    db.update_entry(note_id, note="人工后续备注")
    manual_tag = db.create_tag("人工标签")
    db.batch_update_tags([note_id], [manual_tag["id"]], mode="add")

    rev = client.post(f"/api/agent/proposals/{p_star['id']}/revert", headers=SAME_ORIGIN).json()
    assert rev["restored_entries"] == 1
    assert rev["skipped_conflicts"] == 0
    after = db.get_entry(note_id)
    assert not after["starred"]
    assert after["note"] == "人工后续备注"
    assert "人工标签" in {t["name"] for t in after["tags"]}

    # 2. If file at path is replaced & re-scanned before apply, stale proposal must skip it!
    p_stale = execute_mcp_tool(
        db,
        "findex_submit_organization_plan",
        {
            "title": "过时文件提案",
            "actions": [{"type": "star", "entry_ids": [dup_a], "starred": True}],
        },
    )
    (src / "dup_a.txt").write_text("completely different new content now!", encoding="utf-8")
    scan_mount(db, workspace["mount"]["id"])
    res_stale = client.post(f"/api/agent/proposals/{p_stale['id']}/apply", headers=SAME_ORIGIN).json()
    assert res_stale["result"]["skipped_entries"] == 1
    assert not db.get_entry(dup_a)["starred"]

    # 3. M2: Multiple updates to same collection in one proposal must revert to ORIGINAL state!
    orig_col = db.create_collection("多步合集", "layers", "原始描述", {"exts": ["md"]})
    p_col = execute_mcp_tool(
        db,
        "findex_submit_organization_plan",
        {
            "title": "连续更新同名合集",
            "actions": [
                {"type": "collection", "name": "多步合集", "description": "第一步", "rules": {"exts": ["txt"]}},
                {"type": "collection", "name": "多步合集", "description": "第二步", "rules": {"exts": ["docx"]}},
            ],
        },
    )
    assert client.post(f"/api/agent/proposals/{p_col['id']}/apply", headers=SAME_ORIGIN).status_code == 200
    assert db.get_collection(orig_col["id"])["description"] == "第二步"
    assert client.post(f"/api/agent/proposals/{p_col['id']}/revert", headers=SAME_ORIGIN).status_code == 200
    reverted_col = db.get_collection(orig_col["id"])
    assert reverted_col["description"] == "原始描述"
    assert reverted_col["rules"]["exts"] == ["md"]

    # 4. M4: Proposal-created tag with no remaining refs is cleaned up on revert.
    p_tag = execute_mcp_tool(
        db,
        "findex_submit_organization_plan",
        {
            "title": "临时标签清理验证",
            "actions": [{"type": "tag", "entry_ids": [note_id], "tag_names": ["仅提案新建标签"], "mode": "add"}],
        },
    )
    assert client.post(f"/api/agent/proposals/{p_tag['id']}/apply", headers=SAME_ORIGIN).status_code == 200
    assert any(t["name"] == "仅提案新建标签" for t in db.list_tags())
    assert client.post(f"/api/agent/proposals/{p_tag['id']}/revert", headers=SAME_ORIGIN).status_code == 200
    assert all(t["name"] != "仅提案新建标签" for t in db.list_tags())


def test_h4_write_timeout_never_replays_duplicate_proposal(workspace, monkeypatch: pytest.MonkeyPatch) -> None:
    db = workspace["db"]
    db_path = workspace["db_path"]
    write_runtime_info(url="http://127.0.0.1:9876", token="tok", db_path=db_path, data_dir=db_path.parent)
    try:
        server = FindexMcpServer(db_path=db_path, data_dir=db_path.parent, enable_live_proxy=True)

        def _fake_timeout(*_args, **_kwargs):
            raise TimeoutError("simulated response timeout after server commit")

        monkeypatch.setattr(server, "_send_live_request", _fake_timeout)
        with pytest.raises(RuntimeError, match="拒绝降级重放"):
            server.call_tool(
                "findex_submit_organization_plan",
                {
                    "title": "不可重复提交",
                    "actions": [{"type": "collection", "name": "C1", "rules": {"exts": ["md"]}}],
                },
            )
        # Must NOT have silently fallen back and created a local proposal
        assert db.count_pending_proposals() == 0

        # Idempotent direct execution with same request_id must only create once
        r1 = execute_mcp_tool(
            db,
            "findex_submit_organization_plan",
            {
                "title": "幂等提案",
                "actions": [{"type": "collection", "name": "C2", "rules": {"exts": ["md"]}}],
            },
            request_id="req-fixed-123",
        )
        r2 = execute_mcp_tool(
            db,
            "findex_submit_organization_plan",
            {
                "title": "幂等提案",
                "actions": [{"type": "collection", "name": "C2", "rules": {"exts": ["md"]}}],
            },
            request_id="req-fixed-123",
        )
        assert r1["id"] == r2["id"]
        assert db.count_pending_proposals() == 1
    finally:
        clear_runtime_info(data_dir=db_path.parent)


def test_m1_m3_m7_l2_l3_regressions(workspace) -> None:
    db = workspace["db"]
    hub = workspace["app"].state.event_hub
    client: TestClient = workspace["client"]
    items = execute_mcp_tool(db, "findex_search_entries", {"limit": 50})["items"]
    note_id = items[0]["id"]

    # L2: remove non-existent tag must NOT create it
    rem = execute_mcp_tool(
        db, "findex_batch_tag", {"entry_ids": [note_id], "tag_names": ["根本不存在的标签"], "mode": "remove"}
    )
    assert rem["updated"] == 0
    assert all(t["name"] != "根本不存在的标签" for t in db.list_tags())

    # M3: missing note field rejected (never accidentally clears existing note)
    r_missing_note = client.post(
        "/api/agent/batch/notes",
        json={"entry_ids": [note_id]},
        headers=SAME_ORIGIN,
    )
    assert r_missing_note.status_code == 422

    # M7: REST batch notes + undo emit SSE revision & report active_undo_token
    rev_start = hub.revision
    r_note = client.post(
        "/api/agent/batch/notes",
        json={"entry_ids": [note_id], "note": "通过REST写入", "with_undo": True},
        headers=SAME_ORIGIN,
    )
    assert r_note.status_code == 200
    tok = r_note.json()["undo_token"]
    assert tok
    assert hub.revision == rev_start + 1
    assert client.get("/api/agent/logs").json()["active_undo_token"] == tok

    r_undo = client.post("/api/entries/batch/undo", json={"token": tok}, headers=SAME_ORIGIN)
    assert r_undo.status_code == 200
    assert hub.revision == rev_start + 2
    assert client.get("/api/agent/logs").json()["active_undo_token"] is None

    # M1: disabled mount blocks entry detail AND batch notes
    db.update_mount(workspace["mount"]["id"], {"enabled": False})
    with pytest.raises(LookupError):
        execute_mcp_tool(db, "findex_get_entry_detail", {"entry_id": note_id})
    assert db.batch_update_notes([note_id], "不应该写入") == 0
    db.update_mount(workspace["mount"]["id"], {"enabled": True})

    # L3: strict JSON-RPC validation
    mcp = FindexMcpServer(db_path=workspace["db_path"], enable_live_proxy=False)
    assert mcp.handle_request(["not-an-object"])["error"]["code"] == -32600
    assert mcp.handle_request({"id": 1, "method": "ping"})["error"]["code"] == -32600
    assert mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {}})["error"]["code"] == -32602
    assert mcp.handle_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {}})["error"]["code"] == -32602
