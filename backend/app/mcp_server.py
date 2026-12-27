"""Zero-dependency standard MCP (Model Context Protocol) JSON-RPC 2.0 over stdio server.

Supports both:
- `python -m app.mcp_server` (source/dev mode)
- `Findex.exe --mcp` (standalone single-file Windows portable executable)

When a live Findex desktop/web server is running against the same SQLite database,
tool calls transparently proxy through the loopback HTTP server using the local
internal token (with no system proxy, no HTTP redirects, and per-write idempotency)
so the desktop UI updates in real time via SSE and shares the undo stack.
When Findex desktop is closed, it seamlessly operates directly on the local SQLite DB.
"""

from __future__ import annotations

import argparse
import errno
import json
import secrets
import socket
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, BinaryIO

from .agent_service import (
    MCP_PROMPTS,
    MCP_TOOLS_CATALOG,
    PROTOCOL_VERSION,
    SERVER_NAME,
    SERVER_VERSION,
    execute_mcp_tool,
    is_readonly_tool,
    read_mcp_resource,
    render_mcp_prompt,
)
from .config import DATA_DIR, DB_PATH
from .db import Database
from .local_access import INTERNAL_TOKEN_HEADER
from .runtime_state import read_live_runtime_info, validate_loopback_url

_SUPPORTED_PROTOCOLS = {"2025-06-18", "2025-03-26", "2024-11-05"}
_MCP_RESOURCES = [
    {
        "uri": "findex://overview",
        "name": "Findex 索引总览",
        "description": "当前已挂载目录、分类统计、标签、智能合集与待审批提案概览",
        "mimeType": "application/json",
    },
    {
        "uri": "findex://guide",
        "name": "Findex MCP 零侵入工作流指南",
        "description": "推荐的省 Token 检索与零侵入整理最佳实践",
        "mimeType": "text/markdown",
    },
]


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject any HTTP 3xx redirect so loopback internal tokens can never leave localhost (H5)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, f"拒绝重定向：{msg}", headers, fp)


def _build_loopback_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _NoRedirectHandler(),
    )


def _is_definitely_not_delivered(exc: BaseException) -> bool:
    """True only when the TCP connection was refused before any request reached the live server."""
    reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
    if isinstance(reason, ConnectionRefusedError):
        return True
    if isinstance(reason, OSError) and reason.errno in {
        errno.ECONNREFUSED,
        getattr(errno, "WSAECONNREFUSED", 10061),
    }:
        return True
    return False


class FindexMcpServer:
    def __init__(
        self,
        *,
        db_path: Path | None = None,
        data_dir: Path | None = None,
        agent_name: str = "MCP Agent",
        enable_live_proxy: bool = True,
    ) -> None:
        self.db_path = (db_path or DB_PATH).resolve()
        self.data_dir = (data_dir or self.db_path.parent or DATA_DIR).resolve()
        self.agent_name = agent_name
        self.enable_live_proxy = enable_live_proxy
        self._db: Database | None = None
        self._opener = _build_loopback_opener()

    @property
    def db(self) -> Database:
        if self._db is None:
            self._db = Database(db_path=self.db_path)
        return self._db

    def _send_live_request(
        self,
        url: str,
        token: str,
        tool_name: str,
        arguments: dict[str, Any],
        request_id: str | None,
        timeout: float = 25.0,
    ) -> Any:
        body = json.dumps(
            {
                "tool_name": tool_name,
                "arguments": arguments,
                "agent_name": self.agent_name,
                "request_id": request_id,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{url}/api/agent/mcp-call",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                INTERNAL_TOKEN_HEADER: token,
            },
        )
        with self._opener.open(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("result")

    def _try_live_proxy(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        request_id: str | None,
    ) -> tuple[bool, Any]:
        if not self.enable_live_proxy:
            return False, None
        runtime = read_live_runtime_info(
            expected_db_path=self.db_path,
            data_dir=self.data_dir,
        )
        if not runtime:
            return False, None
        safe_url = validate_loopback_url(str(runtime.get("url") or ""))
        if not safe_url:
            return False, None
        token = str(runtime["token"])
        readonly = is_readonly_tool(tool_name)

        try:
            return True, self._send_live_request(safe_url, token, tool_name, arguments, request_id)
        except urllib.error.HTTPError as exc:
            if 400 <= exc.code < 500:
                raw = exc.read().decode("utf-8", errors="replace")
                try:
                    detail = json.loads(raw).get("detail", raw)
                except Exception:
                    detail = raw
                raise ValueError(str(detail)) from exc
            if readonly:
                return False, None
            # Write outcome is uncertain after 5xx/3xx: NEVER silently replay against local DB (H4).
            raise RuntimeError(
                f"桌面服务返回 HTTP {exc.code}，写操作结果不确定，为防止重复执行已中止降级（request_id={request_id}）"
            ) from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as exc:
            if readonly or _is_definitely_not_delivered(exc):
                return False, None
            # Uncertain write delivery (e.g. response timeout): check idempotency once via DB before failing (H4).
            if request_id:
                cached = self.db.get_idempotent_result(request_id, tool_name)
                if cached is not None:
                    return True, cached
            raise RuntimeError(
                f"与桌面服务通信超时或中断，写操作可能已生效，为防止重复提交已拒绝降级重放（request_id={request_id}）"
            ) from exc

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        request_id = None if is_readonly_tool(tool_name) else secrets.token_hex(16)
        proxied, result = self._try_live_proxy(tool_name, arguments, request_id)
        if proxied:
            return result
        return execute_mcp_tool(
            self.db,
            tool_name,
            arguments,
            event_hub=None,
            agent_name=self.agent_name,
            request_id=request_id,
        )

    def handle_request(self, message: Any) -> dict[str, Any] | None:
        if not isinstance(message, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request: expected JSON object"},
            }

        req_id = message.get("id")
        method = message.get("method")
        if message.get("jsonrpc") != "2.0" or not isinstance(method, str) or not method.strip():
            return {
                "jsonrpc": "2.0",
                "id": req_id if isinstance(req_id, (str, int)) else None,
                "error": {"code": -32600, "message": "Invalid Request: jsonrpc='2.0' and non-empty method are required"},
            }

        raw_params = message.get("params")
        if raw_params is not None and not isinstance(raw_params, dict):
            if req_id is None:
                return None
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Invalid params: expected JSON object"},
            }
        params: dict[str, Any] = raw_params or {}

        # JSON-RPC notifications have no "id" and must not receive a response.
        if req_id is None:
            return None

        try:
            if method == "initialize":
                client_proto = params.get("protocolVersion")
                if not isinstance(client_proto, str) or not client_proto.strip():
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Invalid params: protocolVersion is required"},
                    }
                chosen = client_proto if client_proto in _SUPPORTED_PROTOCOLS else PROTOCOL_VERSION
                client_info = params.get("clientInfo") or {}
                if isinstance(client_info, dict) and client_info.get("name"):
                    self.agent_name = str(client_info["name"])[:60]
                result = {
                    "protocolVersion": chosen,
                    "capabilities": {
                        "tools": {"listChanged": False},
                        "resources": {"subscribe": False, "listChanged": False},
                        "prompts": {"listChanged": False},
                    },
                    "serverInfo": {
                        "name": SERVER_NAME,
                        "version": SERVER_VERSION,
                    },
                    "instructions": (
                        "拾序 · Findex 是零侵入本地文件索引与整理操作台。"
                        "请优先调用 findex_get_overview / findex_search_entries 定位文件，"
                        "调用 findex_read_file_preview 安全只读摘录，"
                        "用 findex_get_version_families 查询版本候选，findex_list_auto_tag_rules 查看本地规则，"
                        "整理时使用 findex_batch_tag / findex_batch_note / findex_submit_organization_plan。"
                        "严禁触碰或删除原始文件。"
                    ),
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {
                    "tools": [
                        {
                            "name": t["name"],
                            "description": f"[{t['level']}] {t['title']}：{t['description']}",
                            "inputSchema": t["inputSchema"],
                            "annotations": t["annotations"],
                        }
                        for t in MCP_TOOLS_CATALOG
                    ]
                }
            elif method == "tools/call":
                tool_name = params.get("name")
                if not isinstance(tool_name, str) or not tool_name.strip():
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Invalid params: tool name is required"},
                    }
                arguments = params.get("arguments")
                if arguments is None:
                    arguments = {}
                if not isinstance(arguments, dict):
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Invalid params: arguments must be a JSON object"},
                    }
                try:
                    payload = self.call_tool(tool_name, arguments)
                    result = {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(payload, ensure_ascii=False, indent=2),
                            }
                        ],
                        "isError": False,
                    }
                except Exception as exc:
                    result = {
                        "content": [{"type": "text", "text": f"Error: {exc}"}],
                        "isError": True,
                    }
            elif method == "resources/list":
                result = {"resources": _MCP_RESOURCES}
            elif method == "resources/read":
                uri = params.get("uri")
                if not isinstance(uri, str) or not uri.strip():
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Invalid params: uri is required"},
                    }
                content = read_mcp_resource(self.db, uri)
                result = {"contents": [content]}
            elif method == "prompts/list":
                result = {"prompts": MCP_PROMPTS}
            elif method == "prompts/get":
                prompt_name = params.get("name")
                if not isinstance(prompt_name, str) or not prompt_name.strip():
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Invalid params: prompt name is required"},
                    }
                prompt_args = params.get("arguments") or {}
                if not isinstance(prompt_args, dict):
                    return {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32602, "message": "Invalid params: arguments must be a JSON object"},
                    }
                result = render_mcp_prompt(prompt_name, prompt_args)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                }

            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except LookupError as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": str(exc)},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": str(exc)},
            }

    def serve_stdio(
        self,
        in_stream: BinaryIO | None = None,
        out_stream: BinaryIO | None = None,
    ) -> int:
        reader = in_stream or (sys.stdin.buffer if sys.stdin else None)
        writer = out_stream or (sys.stdout.buffer if sys.stdout else None)
        if reader is None or writer is None:
            if sys.stderr:
                print("[findex-mcp] stdin/stdout 不可用，无法启动 stdio MCP 服务", file=sys.stderr)
            return 1

        while True:
            raw_line = reader.readline()
            if not raw_line:
                break
            line = raw_line.strip()
            if not line:
                continue
            try:
                message = json.loads(line.decode("utf-8"))
            except Exception as exc:
                err_resp = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": f"Parse error: {exc}"},
                }
                writer.write((json.dumps(err_resp, ensure_ascii=False) + "\n").encode("utf-8"))
                writer.flush()
                continue

            response = self.handle_request(message)
            if response is not None:
                encoded = (json.dumps(response, ensure_ascii=False) + "\n").encode("utf-8")
                writer.write(encoded)
                writer.flush()
        return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="findex-mcp", description="拾序 · Findex MCP stdio server")
    parser.add_argument("--db", type=str, default="", help="指定 SQLite 数据库路径（默认使用便携 data/findex.db）")
    parser.add_argument("--agent-name", type=str, default="MCP Agent", help="默认 Agent 显示名")
    parser.add_argument("--no-live-proxy", action="store_true", help="禁用桌面端实时 HTTP 代理，强制直连本地 DB")
    parser.add_argument("--self-test", action="store_true", help="输出 MCP 工具数量与版本自检信息后退出")
    args = parser.parse_args(argv)

    db_path = Path(args.db).expanduser().resolve() if args.db else DB_PATH
    data_dir = db_path.parent if args.db else DATA_DIR
    server = FindexMcpServer(
        db_path=db_path,
        data_dir=data_dir,
        agent_name=args.agent_name,
        enable_live_proxy=not args.no_live_proxy,
    )
    if args.self_test:
        payload = {
            "ok": True,
            "server": SERVER_NAME,
            "version": SERVER_VERSION,
            "protocol": PROTOCOL_VERSION,
            "tools": len(MCP_TOOLS_CATALOG),
            "db_path": str(db_path),
        }
        out = sys.stdout.buffer if sys.stdout else None
        if out is not None:
            out.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            out.flush()
        return 0
    return server.serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
