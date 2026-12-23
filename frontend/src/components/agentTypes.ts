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
    mcp_json: string
    claude_code_cli: string
    t3_code_json: string
  }
}

export type AgentConnection = 'connecting' | 'connected' | 'reconnecting'

export interface AgentSummary {
  revision: number
  pending_proposals: number
}

export interface AgentEventPayload extends AgentSummary {
  event_type: string
  message: string
  refresh_entries: boolean
  refresh_overview: boolean
  undo_token?: string | null
  undo_seconds?: number
  proposal_id?: number | null
}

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
    skipped_conflicts?: number
  }
  created_at: number
  decided_at: number | null
}

export interface AgentRevertResult {
  proposal: AgentProposal
  restored_entries: number
  removed_collections: number
  skipped_conflicts?: number
}

export interface AgentLogPage {
  items: AgentAuditLog[]
  active_undo_token?: string | null
}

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
