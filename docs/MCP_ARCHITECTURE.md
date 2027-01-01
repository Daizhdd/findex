# 拾序 · Findex MCP Agent 操作台架构与接口契约

> Findex MCP Server `2.0.0` 共 21 个工具，沿用原 MCP 协议版本协商。
> 目标：把 Findex 升级为 **AI Agent 的本地文件零侵入操作台**，通过标准 MCP 协议（`stdio`，`Findex.exe --mcp` / `python -m app.mcp_server`）让任意 Agent 毫秒检索、安全只读摘录、批量打标/备注/建智能合集、提交 L3 人类审批提案，并与 Findex 桌面窗口实时同步、全程可撤销。

---

## 1. 安全底线与三级权限分级

- **零侵入底线**：MCP 与提案箱**绝不暴露**删除、移动、重命名或修改原始文件内容的工具。
- **路径边界**：所有只读文件内容抽取均通过 `actions.py::ensure_entry_safe_path` 校验，仅限已挂载启用目录。
- **同源隔离 + 内部回环 Token**：
  - 本地 FastAPI 启动后将进程内随机 `internal_token` 写入 `DATA_DIR / "runtime.json"`（仅含 `pid / url / token / db_path / started_at`）。
  - `LocalAccessMiddleware` 仅当 `server` 和 `Host` 均为回环地址且 `X-Findex-Internal-Token` 精确匹配时，放行本地 MCP 子进程请求；浏览器跨域隔离逻辑保持 100% 不变。

| 级别 | 能力定位 | 暴露工具 |
| :--- | :--- | :--- |
| **L1 只读感知** | 省 Token 检索与只读内容摘录 | `findex_get_overview`, `findex_list_mounts`, `findex_search_entries`, `findex_get_entry_detail`, `findex_read_file_preview`, `findex_list_tags`, `findex_list_collections`, `findex_get_duplicates`, `findex_get_large_files`, `findex_get_health_summary`, `findex_get_version_families`, `findex_list_auto_tag_rules` |
| **L2 零侵入整理** | 改索引元数据、全留痕、可撤销 | `findex_create_tag`, `findex_batch_tag`, `findex_batch_note`, `findex_batch_star`, `findex_create_or_update_collection`, `findex_preview_mirror_export`, `findex_undo_last_batch` |
| **L3 人类审批提案** | 成套方案推到界面由用户一键采纳/驳回/回滚 | `findex_submit_organization_plan`, `findex_list_proposals` |

---

### 1.1 v2.0.0 新增 L1 工具

原 19 个工具的名称和输入 Schema 保持不变。以下两个工具均带 `readOnlyHint: true`，使用 SQLite 只读快照。桌面回环代理和独立 stdio 使用相同的实现，无需目录正文授权，无需云端模型。

| 工具 | 可选输入 | 结果 |
| --- | --- | --- |
| `findex_get_version_families` | `mount_id`、`q`（最长 1,024 字符）、`limit`（1–100，默认 10） | `total`、`total_files`、`history_bytes`、`limit`、`offset`、`items`。按历史占用排序，每组含 `stem`、`ext`、`count`、`history_bytes`、`latest_id`、`latest_mtime` 和最近 8 份 `members`，不返回绝对路径、标签、备注或正文。 |
| `findex_list_auto_tag_rules` | `{}` | `total`、`rules`。包含停用规则，逐项给出 `id`、`name`、`enabled`、`tag_id`、`tag_name`、`tag_color`、`rules`、`summary` 和运行统计。不会试跑或执行规则。 |

版本线索只用于建议。成员的 `is_latest` 按修改时间、大小和 ID 降序确定。`same_fingerprint_as_latest` 表示大小与非空快速指纹都一致，大于 64 KiB 的文件只采样首尾。禁止据此认定内容完全相同。桌面端的对比和版本标记没有新增 MCP 写入口。

### 1.2 MCP 工具行为声明

`tools/list` 为每个工具返回四个布尔提示。客户端可以据此提示用户，服务端仍独立校验路径、权限和撤销凭证。

- `readOnlyHint` 标记全部 L1 工具、镜像导出预览和提案列表。提交整理提案会新增待审批记录，因此属于写入。
- `destructiveHint` 对批量标签、备注、星标、创建或更新合集、批量撤销为真。这些操作可能覆盖或移除已有整理记录，原文件保持不变。
- `idempotentHint` 对只读工具、按名称复用的标签和按名称创建或更新的合集为真。批量操作会影响撤销凭证，追加备注和提交提案还可能产生重复内容。
- `openWorldHint` 仅对镜像导出预览为真。预览会检查调用方指定的挂载范围外目标路径，但不会创建目录或写入文件。其余工具的访问范围限于 Findex 本机数据和已挂载资料。

## 2. REST API 契约（前后端共享）

### 2.0 版本家族

- `GET /api/version-families` 接收 `mount_id`、`category`、`q`、`sort=bytes|count|latest`、`limit`（默认 12，上限 100）与 `offset`。目录和分类先限定参与归组的档案，关键词命中保留整组。汇总覆盖全部匹配家族，列表含每组完整成员、相对路径、星标、标签和备注。
- `GET /api/version-families/diff?left_id=1&right_id=2` 先检查活跃单文件、目录启用状态和安全路径，再复用快览。返回 `left`、`right`、右减左的 `size_delta` 与 `mtime_delta`（秒）、`kind`、`lines`、`insertions`、`deletions` 与 `truncated`。最多提取每侧 400 行，行类型为 `equal`、`delete`、`insert`，缺失侧行号为 null。无法提取时返回 `kind=metadata` 和 `reason`。
- 同源 `POST /api/version-families/mark` 接收 `latest_id`、`archive_ids`（最多 4,999 份）与可选的 `star_latest`、`latest_tag`、`archive_tag`。标签传 null 可跳过。工作台同时提交 `expected` 中各成员的 ID、大小和修改时间，索引已变返回 409。写事务校验同组后追加标记，返回批量撤销回执并推送 `version_mark`。60 秒内可用原批量接口撤销，遇到后续改动会跳过冲突档案。


### 2.1 `GET /api/overview` 新增可选字段
在原有返回对象中补充：
```ts
agent_summary?: {
  revision: number
  pending_proposals: number
}
```

### 2.2 `GET /api/agent/status`
```ts
export interface McpToolSpec {
  name: string
  level: 'L1' | 'L2' | 'L3'
  title: string
  description: string
}

export interface AgentStatusData {
  protocol_version: string
  server_name: string
  server_version: string
  running_mode: 'desktop' | 'dev'
  executable_path: string
  db_path: string
  revision: number
  pending_proposals: number
  total_audit_logs: number
  tools: McpToolSpec[]
  client_configs: {
    mcp_json: string       // 可直接粘贴到 Cursor / Antigravity / Claude Desktop 的 mcpServers JSON
    claude_code_cli: string // claude mcp add 命令
    t3_code_json: string   // T3 Code / 通用单条配置 JSON
  }
}
```

### 2.3 `GET /api/agent/events` (SSE `text/event-stream`)
- 连接就绪事件 `event: ready`：
  ```json
  {"revision": 12, "pending_proposals": 1}
  ```
- 状态变更事件 `event: update`：
  ```json
  {
    "revision": 13,
    "event_type": "agent_batch_tag",
    "message": "Agent 为 12 个文件追加了标签「项目文档」",
    "pending_proposals": 1,
    "refresh_entries": true,
    "refresh_overview": true,
    "undo_token": "optional-token",
    "undo_seconds": 60,
    "proposal_id": null
  }
  ```
- 每 20s 发送 `: keepalive\n\n`。

### 2.4 L3 提案审批箱
```ts
export type ProposalAction =
  | {
      type: 'tag'
      entry_ids: number[]
      tag_names: string[]
      mode?: 'add' | 'remove' | 'replace'
      reason?: string
    }
  | {
      type: 'note'
      entry_ids: number[]
      note: string
      mode?: 'replace' | 'append'
      reason?: string
    }
  | {
      type: 'star'
      entry_ids: number[]
      starred: boolean
      reason?: string
    }
  | {
      type: 'collection'
      name: string
      icon?: string
      description?: string
      rules: Record<string, unknown>
      reason?: string
    }
  | {
      type: 'review_duplicates'
      entry_ids: number[]
      tag_name?: string
      reason?: string
    }

export interface AgentProposal {
  id: number
  title: string
  summary: string
  agent_name: string
  status: 'pending' | 'applied' | 'rejected' | 'reverted'
  actions: ProposalAction[]
  applied_result: {
    applied_actions?: number
    affected_entries?: number
    created_collections?: string[]
    created_tags?: string[]
    rejected_reason?: string
    reverted_entries?: number
    removed_collections?: number
  }
  created_at: number
  decided_at: number | null
}
```
- `GET /api/agent/proposals?status=all|pending|applied|rejected|reverted&limit=50`  
  返回 `{ items: AgentProposal[], pending_count: number }`
- `POST /api/agent/proposals`  
  Body: `{ title: string, summary?: string, agent_name?: string, actions: ProposalAction[] }`  
  返回 `AgentProposal`
- `POST /api/agent/proposals/{id}/apply`  
  返回 `{ proposal: AgentProposal, result: { applied_actions: number, affected_entries: number, created_collections: string[], created_tags: string[] } }`
- `POST /api/agent/proposals/{id}/reject`  
  Body: `{ reason?: string }`  
  返回 `{ proposal: AgentProposal }`
- `POST /api/agent/proposals/{id}/revert`  
  返回 `{ proposal: AgentProposal, restored_entries: number, removed_collections: number }`

### 2.5 Agent 操作审计日志 & 批量备注
```ts
export interface AgentAuditLog {
  id: number
  agent_name: string
  tool_name: string
  level: 'L1' | 'L2' | 'L3'
  summary: string
  affected_count: number
  detail: Record<string, unknown>
  undo_token: string
  created_at: number
}
```
- `GET /api/agent/logs?limit=50`  
  返回 `{ items: AgentAuditLog[] }`
- `POST /api/agent/batch/notes`  
  Body: `{ entry_ids: number[], note: string, mode?: 'replace' | 'append', with_undo?: boolean }`  
  返回 `BatchReceipt` (`{ ok, updated, changed, undo_token, undo_seconds }`)

---

## 3. MCP 入口与双模式运行

1. **桌面在线模式**：`mcp_server.py` 启动/每次调用时检查 `DATA_DIR / "runtime.json"`，若发现存活的本机 Findex 服务，则通过 `urllib.request` + `X-Findex-Internal-Token` 调用本地 HTTP 接口，所有修改即时广播 SSE 到桌面前端并进入同一撤销栈。
2. **离线直连模式**：若桌面端未打开，`mcp_server.py` 直接操作本地 `Database(DB_PATH)` 执行 L1/L2/L3 全部工具并写入 `agent_audit_logs` / `agent_proposals`，用户下次打开桌面端即可看到全部整理结果与待审批提案。
3. **单文件双入口**：`backend/desktop.py` 在最开头检测 `--mcp` 参数，直接转入 `app.mcp_server.main()`（不初始化 DPI / WebView / Uvicorn，严格保持 `stdout` 仅输出合法 JSON-RPC 2.0 行帧）。
