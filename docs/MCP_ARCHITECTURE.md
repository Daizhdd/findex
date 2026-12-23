# 拾序 · Findex MCP Agent 操作台架构与接口契约

> 状态：实施中（分支 `feat/mcp-agent-workbench`）  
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
| **L1 只读感知** | 省 Token 检索与只读内容摘录 | `findex_get_overview`, `findex_list_mounts`, `findex_search_entries`, `findex_get_entry_detail`, `findex_read_file_preview`, `findex_list_tags`, `findex_list_collections`, `findex_get_duplicates`, `findex_get_large_files`, `findex_get_health_summary` |
| **L2 零侵入整理** | 改索引元数据、全留痕、可撤销 | `findex_create_tag`, `findex_batch_tag`, `findex_batch_note`, `findex_batch_star`, `findex_create_or_update_collection`, `findex_preview_mirror_export`, `findex_undo_last_batch` |
| **L3 人类审批提案** | 成套方案推到界面由用户一键采纳/驳回/回滚 | `findex_submit_organization_plan`, `findex_list_proposals` |

---

## 2. REST API 契约（前后端共享）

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
