"""Core Findex MCP tool catalog, safe read-only preview extraction, and tool execution."""

from __future__ import annotations

import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

from PIL import Image

from .actions import ensure_entry_safe_path, export_mirror
from .auto_tag_rules import list_auto_tag_rules
from .version_families import list_families
from .batch_undo import UNDO_SECONDS
from .config import BASE_DIR, CATEGORY_META, DB_PATH, IS_FROZEN, TEXT_PREVIEW_EXTS
from .db import Database
from .models import (
    AgentProposalCreate,
    BatchNotesRequest,
    BatchStarRequest,
    EntrySearch,
    MirrorExportRequest,
    SmartCollectionCreate,
)
from .office_preview import office_preview
from .runtime_state import AgentEventHub
from .text_preview import decode_prefix
from .scanner import is_index_artifact, resolve_exact_duplicates
from .zip_preview import zip_preview

PROTOCOL_VERSION = "2025-03-26"
SERVER_NAME = "findex"
SERVER_VERSION = "2.0.0"

_PROJECT_MANIFEST_FILES = (
    "README.md",
    "README.MD",
    "readme.md",
    "README.txt",
    "package.json",
    "pyproject.toml",
    "Cargo.toml",
    "go.mod",
)


def _schema(
    properties: dict[str, Any],
    required: list[str] | None = None,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
    }
    if required:
        out["required"] = required
    return out


MCP_TOOLS_CATALOG: list[dict[str, Any]] = [
    # ---------- L1 Read-Only Perception ----------
    {
        "name": "findex_get_overview",
        "level": "L1",
        "title": "获取索引总览",
        "description": "获取本机已挂载目录统计、分类数量、标签总数、智能合集和待审批提案数量（极省 Token 的第一步）。",
        "inputSchema": _schema({}),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_list_mounts",
        "level": "L1",
        "title": "列出挂载目录",
        "description": "列出所有已挂载的本地文件夹及其同步模式、文件数、工程数与最后扫描状态。",
        "inputSchema": _schema({}),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_search_entries",
        "level": "L1",
        "title": "毫秒全文与多维检索",
        "description": "复用 FTS5 全文/拼音索引与多维筛选（分类、扩展名、目录、标签、智能合集、大小、时间、有无备注/标签）检索本地文件与折叠工程。",
        "inputSchema": _schema(
            {
                "q": {"type": "string", "description": "综合搜索文件名、拼音、路径、备注、标签和摘要。可用 文件名:、标签:、摘要:、备注: 或 正文: 前缀限定范围，正文仅匹配用户已手动建立的摘录索引。"},
                "category": {"type": "string", "description": "分类过滤：document/image/video/audio/code/archive/design/project/other"},
                "mount_id": {"type": "integer", "description": "按挂载目录 ID 过滤"},
                "folder": {"type": "string", "description": "指定挂载目录内的相对路径，空字符串表示根目录"},
                "folder_recursive": {"type": "boolean", "default": True, "description": "是否包含下级目录"},
                "tag_id": {"type": "integer", "description": "按标签 ID 过滤"},
                "collection_id": {"type": "integer", "description": "按智能合集 ID 过滤"},
                "starred": {"type": "boolean", "description": "仅看已星标或未星标条目"},
                "exts": {"type": "string", "description": "逗号分隔扩展名，如 pdf,docx,xlsx"},
                "min_size": {"type": "integer", "description": "最小字节数"},
                "max_size": {"type": "integer", "description": "最大字节数"},
                "has_note": {"type": "boolean", "description": "是否已有备注"},
                "has_tags": {"type": "boolean", "description": "是否已有标签"},
                "sort_by": {"type": "string", "enum": ["mtime", "size", "name", "category"]},
                "sort_dir": {"type": "string", "enum": ["asc", "desc"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            }
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_get_entry_detail",
        "level": "L1",
        "title": "读取条目元信息",
        "description": "获取单个文件或折叠工程的完整索引元信息（路径、大小、时间、标签、备注等）。",
        "inputSchema": _schema({"entry_id": {"type": "integer"}}, required=["entry_id"]),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_read_file_preview",
        "level": "L1",
        "title": "只读内容摘录",
        "description": "安全只读抽取文件内容摘录（严格限定已挂载目录）：支持文本/代码、Office(docx/xlsx/pptx)、ZIP 目录树、折叠工程顶层结构与 README、图片分辨率，自动截断省 Token。",
        "inputSchema": _schema(
            {
                "entry_id": {"type": "integer", "description": "Findex 条目 ID"},
                "max_chars": {"type": "integer", "minimum": 200, "maximum": 20000, "default": 6000},
            },
            required=["entry_id"],
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_list_tags",
        "level": "L1",
        "title": "列出全部标签",
        "description": "查看现有虚拟标签及其关联文件数量。",
        "inputSchema": _schema({}),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_list_collections",
        "level": "L1",
        "title": "列出智能合集",
        "description": "查看所有动态智能合集的名称、规则与实时命中数。",
        "inputSchema": _schema({}),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_get_duplicates",
        "level": "L1",
        "title": "获取重复文件组",
        "description": "基于 SHA-256 校验获取精确重复文件组及可释放空间大小。",
        "inputSchema": _schema(
            {
                "full": {"type": "boolean", "default": False, "description": "是否全量校对所有候选组"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
            }
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_get_large_files",
        "level": "L1",
        "title": "获取超大文件排行",
        "description": "按体积从大到小列出占用空间最多的本地文件。",
        "inputSchema": _schema(
            {
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "include_projects": {"type": "boolean", "default": False},
            }
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_get_health_summary",
        "level": "L1",
        "title": "无损健康体检报告",
        "description": "汇总重复文件组数、总浪费空间、最大文件 Top 10 与受保护折叠工程数量。",
        "inputSchema": _schema({"full": {"type": "boolean", "default": False}}),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_get_version_families",
        "level": "L1",
        "title": "版本家族与时间线",
        "description": "按主干名与扩展名查询版本候选，每组列出最近 8 版。时间与快速指纹仅供参考。",
        "inputSchema": _schema({
            "mount_id": {"type": "integer", "minimum": 1},
            "q": {"type": "string", "maxLength": 1024},
            "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
        }),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_list_auto_tag_rules",
        "level": "L1",
        "title": "本地自动打标规则",
        "description": "只读列出本地规则、启用状态、作用范围与目标标签，不执行规则。",
        "inputSchema": _schema({}),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    # ---------- L2 Zero-Intrusion Organization ----------
    {
        "name": "findex_create_tag",
        "level": "L2",
        "title": "创建虚拟标签",
        "description": "幂等创建标签（已存在则直接返回），绝不触碰原文件。",
        "inputSchema": _schema(
            {
                "name": {"type": "string", "minLength": 1, "maxLength": 40},
                "color": {"type": "string", "default": "#C85A32"},
            },
            required=["name"],
        ),
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_batch_tag",
        "level": "L2",
        "title": "批量打标（可撤销）",
        "description": "批量为多个文件追加/移除/覆盖标签（支持直接传 tag_names 自动建标签），返回 undo_token 支持 60 秒内一键撤销。",
        "inputSchema": _schema(
            {
                "entry_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "tag_names": {"type": "array", "items": {"type": "string"}, "description": "标签名称列表（不存在时自动创建）"},
                "tag_ids": {"type": "array", "items": {"type": "integer"}, "description": "已有标签 ID 列表（可选）"},
                "mode": {"type": "string", "enum": ["add", "remove", "replace"], "default": "add"},
            },
            required=["entry_ids"],
        ),
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "findex_batch_note",
        "level": "L2",
        "title": "批量写备注/摘要（可撤销）",
        "description": "批量为文件写入或追加一句话摘要/备注（自动刷新中文拼音与 FTS5 索引），绝不改原文件，支持一键撤销。",
        "inputSchema": _schema(
            {
                "entry_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "note": {"type": "string", "maxLength": 4000},
                "mode": {"type": "string", "enum": ["replace", "append"], "default": "replace"},
            },
            required=["entry_ids", "note"],
        ),
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "findex_batch_star",
        "level": "L2",
        "title": "批量星标收藏（可撤销）",
        "description": "批量星标或取消星标重要文件，返回 undo_token。",
        "inputSchema": _schema(
            {
                "entry_ids": {"type": "array", "items": {"type": "integer"}, "minItems": 1},
                "starred": {"type": "boolean", "default": True},
            },
            required=["entry_ids", "starred"],
        ),
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "findex_create_or_update_collection",
        "level": "L2",
        "title": "创建/更新智能合集",
        "description": "按分类、扩展名、关键词、标签、时间等规则创建或更新动态智能合集，实时同步到桌面侧边栏。",
        "inputSchema": _schema(
            {
                "name": {"type": "string", "minLength": 1, "maxLength": 60},
                "icon": {"type": "string", "default": "layers"},
                "description": {"type": "string", "default": ""},
                "rules": {"type": "object", "description": "SmartCollectionRules JSON 对象"},
            },
            required=["name", "rules"],
        ),
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "findex_preview_mirror_export",
        "level": "L2",
        "title": "预览无损镜像导出",
        "description": "仅预览无损快捷方式/硬链接镜像导出计划（绝不落盘修改磁盘），返回命中数与预览报告。",
        "inputSchema": _schema(
            {
                "target_dir": {"type": "string", "description": "计划导出的目标目录路径"},
                "mount_id": {"type": "integer"},
                "folder": {"type": "string"},
                "folder_recursive": {"type": "boolean", "default": True},
                "mode": {"type": "string", "enum": ["shortcut", "hardlink"], "default": "shortcut"},
                "group_by": {"type": "string", "enum": ["category", "flat", "tag"], "default": "category"},
                "entry_ids": {"type": "array", "items": {"type": "integer"}},
                "collection_id": {"type": "integer"},
                "category": {"type": "string"},
                "tag_id": {"type": "integer"},
                "q": {"type": "string"},
            },
            required=["target_dir"],
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "findex_undo_last_batch",
        "level": "L2",
        "title": "撤销上次批量整理",
        "description": "使用最近一次批量操作返回的 undo_token 立即回滚标签、备注或星标改动。",
        "inputSchema": _schema({"token": {"type": "string", "minLength": 1}}, required=["token"]),
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False},
    },
    # ---------- L3 Human Approval Proposals ----------
    {
        "name": "findex_submit_organization_plan",
        "level": "L3",
        "title": "提交整理审批提案",
        "description": "将成套零侵入整理方案（批量打标、写摘要备注、星标、新建智能合集、标记待复核重复副本）推送到 Findex 桌面提案箱，等待用户一键采纳或驳回。",
        "inputSchema": _schema(
            {
                "title": {"type": "string", "minLength": 1, "maxLength": 120},
                "summary": {"type": "string", "maxLength": 1000},
                "agent_name": {"type": "string", "default": "AI Agent"},
                "actions": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "description": "支持 type: tag / note / star / collection / review_duplicates",
                    },
                },
            },
            required=["title", "actions"],
        ),
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False},
    },
    {
        "name": "findex_list_proposals",
        "level": "L3",
        "title": "查询提案审批状态",
        "description": "查看用户对已提交提案的审批状态（pending / applied / rejected / reverted）。",
        "inputSchema": _schema(
            {
                "status": {"type": "string", "enum": ["all", "pending", "applied", "rejected", "reverted"], "default": "all"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            }
        ),
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
    },
]

_TOOL_BY_NAME = {t["name"]: t for t in MCP_TOOLS_CATALOG}


def list_public_tool_specs() -> list[dict[str, str]]:
    return [
        {
            "name": t["name"],
            "level": t["level"],
            "title": t["title"],
            "description": t["description"],
        }
        for t in MCP_TOOLS_CATALOG
    ]


def _resolve_mcp_command(db_path: Path) -> tuple[str, list[str], dict[str, str], str]:
    """Return (command, args, env, running_mode) pointing to the active database (M6)."""
    resolved_db = db_path.resolve()
    default_db = DB_PATH.resolve()
    if IS_FROZEN:
        exe = str(Path(sys.executable).resolve())
        args = ["--mcp"] if resolved_db == default_db else ["--mcp", "--db", str(resolved_db)]
        return exe, args, {}, "desktop"

    repo_root = BASE_DIR.parent
    dist_exe = repo_root / "dist" / f"v{SERVER_VERSION}" / "Findex.exe"
    if not dist_exe.is_file():
        dist_exe = repo_root / "dist" / "Findex.exe"
    if dist_exe.is_file():
        return str(dist_exe.resolve()), ["--mcp", "--db", str(resolved_db)], {}, "dev"

    python_exe = str(Path(sys.executable).resolve())
    args = ["-m", "app.mcp_server", "--db", str(resolved_db)]
    return python_exe, args, {"PYTHONPATH": str(BASE_DIR.resolve())}, "dev"


def build_agent_status(db: Database, event_hub: AgentEventHub) -> dict[str, Any]:
    cmd, args, env, running_mode = _resolve_mcp_command(db.db_path)
    entry_obj: dict[str, Any] = {"command": cmd, "args": args}
    if env:
        entry_obj["env"] = env

    mcp_json = json.dumps({"mcpServers": {SERVER_NAME: entry_obj}}, ensure_ascii=False, indent=2)
    t3_obj = {"name": SERVER_NAME, **entry_obj}
    t3_code_json = json.dumps(t3_obj, ensure_ascii=False, indent=2)

    cli_parts = ["claude", "mcp", "add", SERVER_NAME]
    for k, v in env.items():
        cli_parts.extend(["-e", f"{k}={v}"])
    cli_parts.append("--")
    cli_parts.append(f'"{cmd}"' if " " in cmd else cmd)
    cli_parts.extend(args)
    claude_code_cli = " ".join(cli_parts)

    return {
        "protocol_version": PROTOCOL_VERSION,
        "server_name": SERVER_NAME,
        "server_version": SERVER_VERSION,
        "running_mode": running_mode,
        "executable_path": cmd,
        "db_path": str(db.db_path.resolve()),
        "revision": event_hub.revision,
        "pending_proposals": db.count_pending_proposals(),
        "total_audit_logs": db.count_agent_audit_logs(),
        "tools": list_public_tool_specs(),
        "client_configs": {
            "mcp_json": mcp_json,
            "claude_code_cli": claude_code_cli,
            "t3_code_json": t3_code_json,
        },
    }


def _compact_entry(item: dict[str, Any]) -> dict[str, Any]:
    """Compact representation tailored to save Agent context tokens."""
    return {
        "id": item["id"],
        "name": item["name"],
        "rel_path": item["rel_path"],
        "mount_id": item["mount_id"],
        "mount_name": item.get("mount_name", ""),
        "category": item["category"],
        "ext": item["ext"],
        "size": item["size"],
        "mtime": item["mtime"],
        "is_project": bool(item["is_project"]),
        "project_type": item.get("project_type", ""),
        "starred": bool(item["starred"]),
        "note": item.get("note", ""),
        "ai_summary": item.get("ai_summary", ""),
        "tags": [t["name"] for t in item.get("tags", [])],
    }


def _is_link_or_reparse(path: Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    if os.name == "nt" and getattr(st, "st_reparse_tag", 0):
        return True
    return False


def _is_safe_project_manifest(candidate: Path, mount_root: Path, db_path: Path) -> Path | None:
    """Strictly verify a folded project's manifest file is a regular file inside the enabled mount (H1)."""
    if _is_link_or_reparse(candidate):
        return None
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(mount_root)
    except (OSError, ValueError):
        return None
    if not resolved.is_file() or is_index_artifact(resolved, db_path):
        return None
    return resolved


def read_entry_preview_text(db: Database, entry_id: int, max_chars: int = 6000) -> dict[str, Any]:
    """Zero-intrusion, token-budgeted read-only preview extraction for Agents."""
    max_chars = max(200, min(int(max_chars), 20000))
    entry, target = ensure_entry_safe_path(db, entry_id)
    mount = db.get_mount(int(entry["mount_id"]))
    if not mount or not mount.get("enabled"):
        raise PermissionError("该条目所属挂载目录已停用，MCP 禁止读取其内容")
    if is_index_artifact(target, db.db_path):
        raise PermissionError("禁止读取 Findex 内部运行与索引文件")
    mount_root = Path(entry["mount_path"]).resolve()
    base_meta = _compact_entry(entry)

    if entry["is_project"]:
        children: list[str] = []
        manifests: dict[str, str] = {}
        budget = max_chars
        try:
            items = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            for child in items[:40]:
                if is_index_artifact(child, db.db_path):
                    continue
                children.append(f"{child.name}/" if child.is_dir() else child.name)
            for fname in _PROJECT_MANIFEST_FILES:
                safe_file = _is_safe_project_manifest(target / fname, mount_root, db.db_path)
                if safe_file is not None and budget > 200:
                    try:
                        with safe_file.open("rb") as fh:
                            raw = fh.read(min(4096, budget * 2))
                        text, encoding = decode_prefix(raw, len(raw) == min(4096, budget * 2))
                        if encoding != "binary" and text.strip():
                            snippet = text[: min(len(text), max(400, budget // 2))]
                            manifests[fname] = snippet
                            budget -= len(snippet)
                    except OSError:
                        continue
        except OSError as exc:
            return {"entry": base_meta, "kind": "project", "error": str(exc)}
        return {
            "entry": base_meta,
            "kind": "project",
            "top_level_items": children,
            "manifests": manifests,
        }

    ext = (entry["ext"] or "").lower()
    if ext == ".zip":
        zp = zip_preview(target)
        members = zp.get("members", [])[:80]
        return {
            "entry": base_meta,
            "kind": "zip",
            "file_count": zp.get("file_count", 0),
            "total_size": zp.get("total_size", 0),
            "encrypted_count": zp.get("encrypted_count", 0),
            "truncated": zp.get("truncated", False) or len(zp.get("members", [])) > 80,
            "members": [m["path"] for m in members],
        }

    if ext in {".docx", ".xlsx", ".pptx"}:
        op = office_preview(target)
        if op.get("kind") != "office":
            return {"entry": base_meta, "kind": "none", "reason": op.get("reason", "无法解析 Office 文档")}
        lines: list[str] = []
        used = 0
        truncated = False
        for page in op.get("pages", []):
            header = f"## {page.get('title', '')}"
            lines.append(header)
            used += len(header) + 1
            for block in page.get("blocks", []):
                bkind = block.get("kind")
                if bkind in ("heading", "paragraph"):
                    chunk = str(block.get("text") or "").strip()
                elif bkind in ("table", "sheet"):
                    rows = block.get("rows") or []
                    chunk = "\n".join(" | ".join(str(c) for c in row) for row in rows[:40])
                else:
                    chunk = ""
                if not chunk:
                    continue
                if used + len(chunk) > max_chars:
                    lines.append(chunk[: max(0, max_chars - used)])
                    truncated = True
                    break
                lines.append(chunk)
                used += len(chunk) + 1
            if truncated:
                break
        return {
            "entry": base_meta,
            "kind": "office",
            "content": "\n".join(lines),
            "truncated": truncated,
        }

    if entry["category"] == "image" and target.is_file():
        meta: dict[str, Any] = {"entry": base_meta, "kind": "image"}
        try:
            with Image.open(target) as im:
                meta["width"] = im.width
                meta["height"] = im.height
                meta["format"] = im.format or ""
                meta["mode"] = im.mode
        except Exception as exc:
            meta["reason"] = f"图片元信息读取失败：{exc}"
        return meta

    is_text_candidate = ext in TEXT_PREVIEW_EXTS or (ext == "" and target.is_file() and entry["size"] <= 256 * 1024)
    if is_text_candidate and target.is_file():
        try:
            read_limit = min(max_chars * 4, 64 * 1024)
            with target.open("rb") as fh:
                raw = fh.read(read_limit + 1)
            truncated = len(raw) > read_limit
            text, encoding = decode_prefix(raw[:read_limit], truncated)
            if encoding == "binary":
                return {"entry": base_meta, "kind": "binary", "reason": "检测到二进制内容，已跳过正文读取"}
            if len(text) > max_chars:
                text = text[:max_chars]
                truncated = True
            return {
                "entry": base_meta,
                "kind": "text",
                "content": text,
                "truncated": truncated,
            }
        except OSError as exc:
            return {"entry": base_meta, "kind": "none", "reason": str(exc)}

    return {
        "entry": base_meta,
        "kind": "metadata_only",
        "reason": "媒体或专业二进制格式，已返回索引元信息（零侵入不解析原始二进制流）。",
    }


def _resolve_tag_ids(
    db: Database,
    tag_names: list[str],
    tag_ids: list[int],
    *,
    create_missing: bool = True,
) -> tuple[list[int], list[str]]:
    resolved_ids = list(dict.fromkeys(int(x) for x in tag_ids))
    resolved_names: list[str] = []
    existing_by_name = {t["name"]: int(t["id"]) for t in db.list_tags()} if not create_missing else {}
    for name in tag_names:
        clean = str(name).strip()
        if not clean:
            continue
        if create_missing:
            tag = db.create_tag(clean)
            tid = int(tag["id"])
        else:
            tid = existing_by_name.get(clean, 0)
            if not tid:
                continue
        if tid not in resolved_ids:
            resolved_ids.append(tid)
        resolved_names.append(clean)
    return resolved_ids, resolved_names


def is_readonly_tool(tool_name: str) -> bool:
    spec = _TOOL_BY_NAME.get(tool_name)
    if not spec:
        return False
    return bool(spec.get("annotations", {}).get("readOnlyHint"))


def execute_mcp_tool(
    db: Database,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    *,
    event_hub: AgentEventHub | None = None,
    agent_name: str = "MCP Agent",
    request_id: str | None = None,
) -> dict[str, Any]:
    """Execute a Findex MCP tool directly against Database with audit, idempotency & optional SSE publish."""
    spec = _TOOL_BY_NAME.get(tool_name)
    if not spec:
        raise ValueError(f"未知 MCP 工具：{tool_name}")
    readonly = is_readonly_tool(tool_name)
    if request_id and not readonly:
        cached = db.get_idempotent_result(request_id, tool_name)
        if cached is not None:
            return cached

    result = _execute_mcp_tool_inner(
        db,
        spec,
        tool_name,
        dict(arguments or {}),
        event_hub=event_hub,
        agent_name=agent_name,
    )
    if request_id and not readonly:
        db.save_idempotent_result(request_id, tool_name, result)
    return result


def _execute_mcp_tool_inner(
    db: Database,
    spec: dict[str, Any],
    tool_name: str,
    args: dict[str, Any],
    *,
    event_hub: AgentEventHub | None = None,
    agent_name: str = "MCP Agent",
) -> dict[str, Any]:
    level = spec["level"]

    def _emit(
        *,
        event_type: str,
        message: str,
        affected: int = 0,
        detail: dict[str, Any] | None = None,
        undo_token: str | None = None,
        undo_seconds: int = 0,
        refresh_entries: bool = True,
        refresh_overview: bool = True,
        proposal_id: int | None = None,
    ) -> None:
        db.record_agent_audit(
            tool_name=tool_name,
            level=level,
            summary=message,
            affected_count=affected,
            detail=detail,
            undo_token=undo_token or "",
            agent_name=agent_name,
        )
        if event_hub is not None:
            event_hub.publish(
                event_type=event_type,
                message=message,
                pending_proposals=db.count_pending_proposals(),
                refresh_entries=refresh_entries,
                refresh_overview=refresh_overview,
                undo_token=undo_token,
                undo_seconds=undo_seconds,
                proposal_id=proposal_id,
            )

    # ---------- L1 ----------
    if tool_name == "findex_get_overview":
        return {
            "stats": db.get_overview_stats(),
            "category_meta": CATEGORY_META,
            "mounts": db.list_mounts(),
            "tags": db.list_tags(),
            "collections": [
                {"id": c["id"], "name": c["name"], "description": c["description"], "count": c["count"]}
                for c in db.list_collections()
            ],
            "pending_proposals": db.count_pending_proposals(),
        }

    if tool_name == "findex_list_mounts":
        return {"mounts": db.list_mounts()}

    if tool_name == "findex_get_version_families":
        return list_families(db, mount_id=int(args["mount_id"]) if "mount_id" in args else None,
                             q=str(args.get("q", ""))[:1024], limit=max(1, min(int(args.get("limit", 10)), 100)),
                             compact=True)

    if tool_name == "findex_list_auto_tag_rules":
        rules = list_auto_tag_rules(db)
        return {"rules": rules, "total": len(rules)}

    if tool_name == "findex_search_entries":
        if "limit" in args:
            args["limit"] = min(int(args["limit"]), 200)
        else:
            args["limit"] = 50
        params = EntrySearch.model_validate(args)
        rules = None
        if params.collection_id is not None:
            col = db.get_collection(params.collection_id)
            if not col:
                raise LookupError("智能合集不存在")
            rules = col["rules"]
        items, total = db.query_entries(rules=rules, **params.model_dump(exclude={"collection_id"}))
        return {
            "total": total,
            "returned": len(items),
            "offset": params.offset,
            "items": [_compact_entry(x) for x in items],
        }

    if tool_name == "findex_get_entry_detail":
        entry = db.get_entry(int(args["entry_id"]), enabled_only=True)
        if not entry:
            raise LookupError("条目不存在或所属挂载目录已停用")
        return entry

    if tool_name == "findex_read_file_preview":
        return read_entry_preview_text(
            db,
            int(args["entry_id"]),
            max_chars=int(args.get("max_chars", 6000)),
        )

    if tool_name == "findex_list_tags":
        return {"tags": db.list_tags()}

    if tool_name == "findex_list_collections":
        return {"collections": db.list_collections()}

    if tool_name == "findex_get_duplicates":
        coverage: dict[str, Any] = {}
        full = bool(args.get("full", False))
        limit = max(1, min(int(args.get("limit", 30)), 100))
        groups = resolve_exact_duplicates(db, full=full, coverage=coverage)
        compact_groups = [
            {
                "hash": g["hash"][:16],
                "size": g["size"],
                "wasted_size": g["wasted_size"],
                "count": g["count"],
                "items": [_compact_entry(it) for it in g["items"]],
            }
            for g in groups[:limit]
        ]
        return {
            "group_count": len(groups),
            "total_wasted_size": sum(g["wasted_size"] for g in groups),
            "coverage": coverage,
            "groups": compact_groups,
        }

    if tool_name == "findex_get_large_files":
        limit = max(1, min(int(args.get("limit", 20)), 100))
        include_projects = bool(args.get("include_projects", False))
        items = db.get_largest_entries(limit=limit, include_projects=include_projects)
        return {"items": [_compact_entry(x) for x in items]}

    if tool_name == "findex_get_health_summary":
        coverage = {}
        duplicates = resolve_exact_duplicates(db, full=bool(args.get("full", False)), coverage=coverage)
        largest = db.get_largest_entries(limit=10, include_projects=False)
        projects, project_total = db.query_entries(
            rules={"only_projects": True}, sort_by="size", sort_dir="desc", limit=20, offset=0
        )
        return {
            "duplicate_group_count": len(duplicates),
            "total_wasted_size": sum(g["wasted_size"] for g in duplicates),
            "duplicate_check": coverage,
            "largest_files": [_compact_entry(x) for x in largest],
            "protected_project_count": project_total,
            "protected_projects_sample": [_compact_entry(x) for x in projects[:10]],
        }

    # ---------- L2 ----------
    if tool_name == "findex_create_tag":
        name = str(args.get("name") or "").strip()
        if not name:
            raise ValueError("标签名不能为空")
        color = str(args.get("color") or "#C85A32")
        tag = db.create_tag(name, color)
        _emit(
            event_type="agent_create_tag",
            message=f"Agent 创建/复用了标签「{tag['name']}」",
            affected=1,
            detail={"tag_id": tag["id"], "name": tag["name"]},
            refresh_entries=False,
            refresh_overview=True,
        )
        return tag

    if tool_name == "findex_batch_tag":
        entry_ids = [int(x) for x in (args.get("entry_ids") or [])]
        tag_names = [str(x) for x in (args.get("tag_names") or [])]
        tag_ids_in = [int(x) for x in (args.get("tag_ids") or [])]
        mode = str(args.get("mode") or "add")
        if not entry_ids:
            raise ValueError("entry_ids 不能为空")
        if mode not in ("add", "remove", "replace"):
            raise ValueError(f"不支持的打标模式：{mode}")
        if not tag_names and not tag_ids_in and mode != "replace":
            raise ValueError("请提供至少一个 tag_names 或 tag_ids")
        tag_ids, created_names = _resolve_tag_ids(
            db, tag_names, tag_ids_in, create_missing=(mode != "remove")
        )
        if not tag_ids and mode == "remove":
            return {
                "ok": True,
                "updated": 0,
                "changed": 0,
                "mode": mode,
                "tag_ids": [],
                "undo_token": None,
                "undo_seconds": UNDO_SECONDS,
            }
        receipt: dict[str, Any] = {}
        updated = db.batch_update_tags(entry_ids, tag_ids, mode=mode, receipt=receipt)
        verb = {"add": "追加", "remove": "移除", "replace": "覆盖"}.get(mode, "更新")
        tag_label = "、".join(created_names[:4]) if created_names else f"{len(tag_ids)} 个标签"
        msg = f"Agent 为 {updated} 个文件{verb}了标签「{tag_label}」"
        _emit(
            event_type="agent_batch_tag",
            message=msg,
            affected=updated,
            detail={"mode": mode, "tag_ids": tag_ids, "tag_names": created_names, "changed": receipt.get("changed", 0)},
            undo_token=receipt.get("undo_token"),
            undo_seconds=int(receipt.get("undo_seconds") or 0),
        )
        return {"ok": True, "updated": updated, "mode": mode, "tag_ids": tag_ids, **receipt}

    if tool_name == "findex_batch_note":
        req = BatchNotesRequest.model_validate({**args, "with_undo": True})
        receipt = {}
        updated = db.batch_update_notes(req.entry_ids, req.note, mode=req.mode, receipt=receipt)
        verb = "写入" if req.mode == "replace" else "追加"
        msg = f"Agent 为 {updated} 个文件{verb}了备注/摘要"
        _emit(
            event_type="agent_batch_note",
            message=msg,
            affected=updated,
            detail={"mode": req.mode, "note_preview": req.note[:120], "changed": receipt.get("changed", 0)},
            undo_token=receipt.get("undo_token"),
            undo_seconds=int(receipt.get("undo_seconds") or 0),
        )
        return {"ok": True, "updated": updated, "mode": req.mode, **receipt}

    if tool_name == "findex_batch_star":
        req = BatchStarRequest.model_validate({**args, "with_undo": True})
        receipt = {}
        updated = db.batch_update_starred(req.entry_ids, req.starred, receipt=receipt)
        msg = f"Agent {'星标收藏' if req.starred else '取消收藏'}了 {updated} 个文件"
        _emit(
            event_type="agent_batch_star",
            message=msg,
            affected=updated,
            detail={"starred": req.starred, "changed": receipt.get("changed", 0)},
            undo_token=receipt.get("undo_token"),
            undo_seconds=int(receipt.get("undo_seconds") or 0),
        )
        return {"ok": True, "updated": updated, "starred": req.starred, **receipt}

    if tool_name == "findex_create_or_update_collection":
        if "rules" not in args or not isinstance(args.get("rules"), dict):
            raise ValueError("必须显式提供 rules 规则对象")
        req = SmartCollectionCreate.model_validate(args)
        existing = next((c for c in db.list_collections() if c["name"] == req.name), None)
        if existing:
            col = db.update_collection(
                int(existing["id"]),
                {
                    "icon": req.icon,
                    "description": req.description,
                    "rules": req.rules.model_dump(),
                },
            )
            action_verb = "更新"
        else:
            col = db.create_collection(req.name, req.icon, req.description, req.rules.model_dump())
            action_verb = "新建"
        assert col is not None
        _emit(
            event_type="agent_collection",
            message=f"Agent {action_verb}了智能合集「{col['name']}」（匹配 {col['count']} 项）",
            affected=int(col["count"]),
            detail={"collection_id": col["id"], "name": col["name"], "action": action_verb},
            refresh_entries=False,
            refresh_overview=True,
        )
        return col

    if tool_name == "findex_preview_mirror_export":
        # Always force preview=True so MCP never writes files to arbitrary folders unattended.
        req = MirrorExportRequest.model_validate({**args, "preview": True})
        return export_mirror(db, **req.model_dump())

    if tool_name == "findex_undo_last_batch":
        token = str(args.get("token") or "").strip()
        if not token:
            raise ValueError("撤销 token 不能为空")
        restored, skipped = db.undo_batch(token)
        _emit(
            event_type="agent_undo",
            message=f"Agent 已撤销批量操作，恢复 {restored} 条档案",
            affected=restored,
            detail={"restored": restored, "skipped": skipped},
        )
        return {"ok": True, "restored": restored, "skipped": skipped}

    # ---------- L3 ----------
    if tool_name == "findex_submit_organization_plan":
        req = AgentProposalCreate.model_validate(
            {
                "title": args.get("title"),
                "summary": args.get("summary", ""),
                "agent_name": args.get("agent_name") or agent_name,
                "actions": args.get("actions") or [],
            }
        )
        proposal = db.create_agent_proposal(
            title=req.title,
            summary=req.summary,
            agent_name=req.agent_name,
            actions=[a.model_dump() for a in req.actions],
        )
        _emit(
            event_type="agent_proposal_created",
            message=f"收到新的 Agent 整理提案「{proposal['title']}」，请在操作台审批",
            affected=len(proposal["actions"]),
            detail={"proposal_id": proposal["id"], "action_count": len(proposal["actions"])},
            refresh_entries=False,
            refresh_overview=True,
            proposal_id=proposal["id"],
        )
        return proposal

    if tool_name == "findex_list_proposals":
        status = str(args.get("status") or "all")
        limit = max(1, min(int(args.get("limit", 20)), 100))
        return {
            "pending_count": db.count_pending_proposals(),
            "items": db.list_agent_proposals(status=status, limit=limit),
        }

    raise ValueError(f"未实现的工具：{tool_name}")


MCP_PROMPTS: list[dict[str, Any]] = [
    {
        "name": "organize-folder",
        "description": "让 Agent 零侵入整理指定挂载目录：先检索与只读抽样，再自动打标、写摘要并提交智能合集提案。",
        "arguments": [
            {"name": "focus", "description": "希望整理的目录名或文件主题（可选）", "required": False},
        ],
    },
    {
        "name": "summarize-documents",
        "description": "批量只读抽取未写备注的文档/Office/工程 README，提炼一句话摘要写回 Findex 备注。",
        "arguments": [
            {"name": "limit", "description": "本次最多处理文件数（默认 15）", "required": False},
        ],
    },
    {
        "name": "audit-duplicates",
        "description": "调用无损体检分析重复大文件，绝不删原文件，而是提交一份 L3 人类审批提案供用户复核。",
        "arguments": [],
    },
]


def render_mcp_prompt(name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
    args = arguments or {}
    if name == "organize-folder":
        focus = str(args.get("focus") or "所有已挂载目录").strip()
        text = (
            f"请使用 Findex MCP 工具对我电脑中的「{focus}」进行零侵入智能整理：\n"
            "1. 先调用 `findex_get_overview` 和 `findex_search_entries` 了解文件结构与现有标签，严禁直接遍历磁盘。\n"
            "2. 对需要理解内容的文档、Office 文件、ZIP 或折叠工程，调用 `findex_read_file_preview` 只读摘录。\n"
            "3. 将整理方案（按主题打标、补充一句话摘要备注、建议新建的动态智能合集）优先通过 `findex_submit_organization_plan` 提交到我的桌面审批箱，或按我的指令直接执行可撤销的 L2 批量整理。"
        )
        return {"description": "零侵入目录整理工作流", "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
    if name == "summarize-documents":
        limit = str(args.get("limit") or "15")
        text = (
            f"请调用 `findex_search_entries(has_note=false, limit={limit})` 找到尚未填写备注的重点文档与折叠工程，"
            "逐个调用 `findex_read_file_preview` 提取核心主题，然后通过 `findex_batch_note` 或 `findex_submit_organization_plan` 写入精炼的一句话中文摘要（严禁触碰原文件）。"
        )
        return {"description": "批量文档只读摘要工作流", "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
    if name == "audit-duplicates":
        text = (
            "请调用 `findex_get_health_summary` 与 `findex_get_duplicates` 分析我电脑里的精确重复文件与占用空间大户。"
            "不要删除任何原始文件，请用 `findex_submit_organization_plan` 提交一份包含 `review_duplicates` 动作的审批提案，说明哪些副本建议复核清理及预计释放空间。"
        )
        return {"description": "无损重复文件审计提案", "messages": [{"role": "user", "content": {"type": "text", "text": text}}]}
    raise LookupError(f"未知 Prompt：{name}")


def read_mcp_resource(db: Database, uri: str) -> dict[str, Any]:
    if uri == "findex://overview":
        data = execute_mcp_tool(db, "findex_get_overview", {})
        return {
            "uri": uri,
            "mimeType": "application/json",
            "text": json.dumps(data, ensure_ascii=False, indent=2),
        }
    if uri == "findex://guide":
        guide = (
            "# 拾序 · Findex MCP 使用指南\n\n"
            "- 零侵入底线：所有工具仅读写 Findex 索引元数据，绝不移动、重命名或删除用户原始文件。\n"
            "- 推荐顺序：findex_get_overview -> findex_search_entries -> findex_read_file_preview -> "
            "findex_batch_tag / findex_batch_note 或 findex_submit_organization_plan。\n"
            f"- 批量撤销窗口：{UNDO_SECONDS} 秒，支持桌面端 Ctrl+Z 或 findex_undo_last_batch。\n"
        )
        return {"uri": uri, "mimeType": "text/markdown", "text": guide}
    raise LookupError(f"未知资源 URI：{uri}")
