import { useEffect, useRef, useState } from 'react'
import {
  Activity, Bot, Check, ChevronDown, Copy, Database, FileCheck2, Inbox, LoaderCircle,
  Monitor, Plug, RefreshCw, ShieldCheck, Terminal, Undo2, X,
} from 'lucide-react'
import { api } from '../api'
import { formatDateTime, formatRelativeTime } from '../utils'
import { AgentProposalCard, proposalLabels, revertSummary, type Decision, type ProposalFilter } from './AgentProposalCard'
import type { AgentAuditLog, AgentConnection, AgentLogPage, AgentProposal, AgentStatusData } from './agentTypes'
import { Dialog } from './Dialog'
import './agentWorkbench.css'

const tabs = [
  { id: 'inbox', label: '提案审批箱', icon: Inbox },
  { id: 'config', label: 'MCP 接入配置', icon: Plug },
  { id: 'logs', label: 'Agent 动态日志', icon: Activity },
] as const
type Tab = typeof tabs[number]['id']
const connections = { connecting: '正在连接', connected: '实时同步中', reconnecting: '正在重连' }
const levels = { L1: '只读感知', L2: '零侵入整理（可撤销）', L3: '人类审批提案' } as const

interface Props {
  connection: AgentConnection
  revision?: number
  pendingProposals: number
  onClose: () => void
  onNotify: (message: string) => void
  onDecision: (proposal: AgentProposal, message: string) => void
  onUndo: (token: string) => Promise<boolean>
  activeUndoToken?: string
  undoneToken?: string
  toast: string | null
}

export function AgentWorkbenchModal({
  connection, revision, pendingProposals, onClose, onNotify, onDecision, onUndo, activeUndoToken, undoneToken, toast,
}: Props) {
  const [tab, setTab] = useState<Tab>(pendingProposals ? 'inbox' : 'config')
  const [filter, setFilter] = useState<ProposalFilter>(pendingProposals ? 'pending' : 'all')
  const [status, setStatus] = useState<AgentStatusData>()
  const [proposals, setProposals] = useState<AgentProposal[]>()
  const [logPage, setLogPage] = useState<AgentLogPage>()
  const logs = logPage?.items
  const [reload, setReload] = useState(0)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [working, setWorking] = useState<number>()
  const [expiredToken, setExpiredToken] = useState<string>()
  const busy = working !== undefined
  const data = tab === 'inbox' ? proposals : tab === 'logs' ? logs : status
  const liveRevision = tab === 'config' ? undefined : revision
  const chooseInitial = useRef(revision === undefined)
  const pending = revision === undefined ? status?.pending_proposals ?? pendingProposals : pendingProposals

  // Only older servers omit the field. Null and an empty string explicitly invalidate all receipts.
  const serverToken = logPage?.active_undo_token
  const latestToken = serverToken !== undefined ? serverToken : activeUndoToken ??
    logs?.find(log => log.level === 'L2' && (log.undo_token || log.tool_name === 'findex_undo_last_batch'))?.undo_token
  const activeBatch = latestToken ? logs?.find(log => log.level === 'L2' && log.undo_token === latestToken) : undefined
  useEffect(() => {
    if (!activeBatch || (serverToken === undefined && activeUndoToken)) return
    const remaining = (activeBatch.created_at + 60) * 1000 - Date.now()
    if (remaining <= 0) {
      setExpiredToken(activeBatch.undo_token)
      return
    }
    const timer = window.setTimeout(() => setExpiredToken(activeBatch.undo_token), remaining)
    return () => window.clearTimeout(timer)
  }, [activeBatch, serverToken, activeUndoToken])

  useEffect(() => {
    if (chooseInitial.current && revision !== undefined) {
      chooseInitial.current = false
      if (pendingProposals) {
        setTab('inbox')
        setFilter('pending')
      }
    }
  }, [revision, pendingProposals])

  const [loadedRevision, setLoadedRevision] = useState(liveRevision)
  useEffect(() => {
    let live = true
    setLoadedRevision(liveRevision)
    setError('')
    setLoading(true)
    async function load() {
      if (tab === 'inbox') {
        const result = await api.listAgentProposals(filter)
        if (live) setProposals(result.items)
      } else if (tab === 'logs') {
        const result = await api.listAgentLogs()
        if (live) setLogPage(result)
      } else {
        const result = await api.getAgentStatus()
        if (!live) return
        setStatus(result)
        if (chooseInitial.current && result.pending_proposals) {
          setFilter('pending')
          setTab('inbox')
        }
        chooseInitial.current = false
      }
    }
    load().catch(err => {
      if (live) setError(err instanceof Error ? err.message : '加载失败，请重试')
    }).finally(() => {
      if (live) setLoading(false)
    })
    return () => { live = false }
  }, [tab, filter, reload])

  // Opening a tab or changing its filter loads immediately. Batch live updates separately.
  const needsReload = liveRevision !== loadedRevision
  useEffect(() => {
    if (!needsReload) return
    const timer = window.setTimeout(() => setReload(value => value + 1), 150)
    return () => window.clearTimeout(timer)
  }, [needsReload])

  function selectTab(next: Tab) {
    chooseInitial.current = false
    if (tab === next || busy) return
    setLoading(true)
    setError('')
    setTab(next)
  }

  async function decide(id: number, decision: Decision, reason?: string) {
    if (busy) return
    setWorking(id)
    try {
      let proposal: AgentProposal
      let message: string
      if (decision === 'apply') {
        const response = await api.applyAgentProposal(id)
        proposal = response.proposal
        message = `已采纳提案 · 影响 ${response.result.affected_entries} 项`
      } else if (decision === 'reject') {
        proposal = (await api.rejectAgentProposal(id, reason)).proposal
        message = '已驳回提案'
      } else {
        const result = await api.revertAgentProposal(id)
        proposal = result.proposal
        message = revertSummary(result.restored_entries, result.removed_collections, result.skipped_conflicts)
      }
      setProposals(items => items?.map(item => item.id === id ? proposal : item)
        .filter(item => filter === 'all' || item.status === filter))
      onDecision(proposal, message)
    } catch (err) {
      onNotify(err instanceof Error ? err.message : '处理提案失败，请重试')
      setReload(value => value + 1)
    } finally {
      setWorking(undefined)
    }
  }

  async function undo(log: AgentAuditLog) {
    if (busy) return
    setWorking(log.id)
    try {
      if (await onUndo(log.undo_token)) setReload(value => value + 1)
      else setExpiredToken(log.undo_token)
    } finally {
      setWorking(undefined)
    }
  }

  return (
    <Dialog kind="collection" label="Agent · MCP 操作台" onClose={onClose} locked={busy}>
      <div className="agent-workbench">
        <header className="fx-header">
          <span className="agent-mark"><Bot size={24} /></span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
              <h2>Agent · MCP 操作台</h2>
              <span className={'agent-badge agent-connection ' + connection} role="status">
                {connections[connection]}
              </span>
            </div>
            <p className="fx-sub mt-1 flex items-center gap-1.5">
              <ShieldCheck size={14} className="shrink-0 text-[var(--forest)]" />
              只整理本地索引，不移动、重命名或修改原文件
            </p>
          </div>
          <button className="fx-btn fx-icon" aria-label="关闭操作台" disabled={busy} onClick={onClose}><X size={18} /></button>
        </header>
        <div className="agent-tabs">
          <div role="tablist" aria-label="操作台视图">
            {tabs.map(({ id, label, icon: Icon }, index) => (
              <button key={id} id={'agent-' + id} role="tab" aria-selected={tab === id}
                tabIndex={tab === id ? 0 : -1} aria-controls="agent-panel" disabled={busy}
                onClick={() => selectTab(id)}
                onKeyDown={e => {
                  const next = e.key === 'ArrowRight' ? (index + 1) % tabs.length
                    : e.key === 'ArrowLeft' ? (index + tabs.length - 1) % tabs.length
                    : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : -1
                  if (next < 0) return
                  e.preventDefault()
                  selectTab(tabs[next].id)
                  document.getElementById('agent-' + tabs[next].id)?.focus()
                }}>
                <Icon size={16} />{label}
                {id === 'inbox' && <span className={pending ? 'agent-count' : 'agent-zero'}>{pending}</span>}
              </button>
            ))}
          </div>
          <button className="fx-btn fx-icon" aria-label="刷新当前视图" title="刷新当前视图"
            disabled={busy || loading} onClick={() => setReload(value => value + 1)}>
            <RefreshCw size={15} className={loading ? 'animate-spin' : ''} />
          </button>
        </div>
        <section role="tabpanel" id="agent-panel" aria-labelledby={'agent-' + tab} className="agent-panel">
          {tab === 'inbox' && (
            <div className="agent-filters" role="group" aria-label="提案状态">
              {(Object.keys(proposalLabels) as ProposalFilter[]).map(key => (
                <button className="fx-btn" key={key} disabled={busy} aria-pressed={filter === key}
                  onClick={() => {
                    if (filter === key) return
                    setProposals(undefined)
                    setLoading(true)
                    setFilter(key)
                  }}>{proposalLabels[key]}</button>
              ))}
            </div>
          )}
          <div className="fx-scroll agent-body" key={tab + filter} aria-busy={loading}>
            {error && <div role="alert" className="fx-error mb-3 flex items-center justify-between gap-2">
              {error}<button className="fx-btn fx-outline" onClick={() => setReload(value => value + 1)}>重试</button>
            </div>}
            {loading && !data && <div className="agent-empty" role="status"><LoaderCircle size={22} className="animate-spin" />正在加载…</div>}
            {tab === 'inbox' && proposals && (
              proposals.length ? <div className="space-y-3">
                {proposals.map(proposal => (
                  <AgentProposalCard key={proposal.id} proposal={proposal} busy={busy || loading}
                    working={working === proposal.id} onDecide={decide} />
                ))}
              </div> : <div className="agent-empty">
                <FileCheck2 size={30} />
                <h3>{filter === 'all' ? '还没有整理提案' : `暂无${proposalLabels[filter]}提案`}</h3>
                {filter === 'all' ? <p>让 Agent 提交整理方案，在这里预览并审批。</p> :
                  <button className="fx-btn fx-outline" onClick={() => { setProposals(undefined); setFilter('all') }}>查看全部提案</button>}
              </div>
            )}
            {tab === 'config' && status && <Configuration status={status} onNotify={onNotify} />}
            {tab === 'logs' && logs && (
              logs.length ? <ol className="agent-card agent-timeline">
                {logs.map(log => (
                  <li key={log.id}>
                    <span className={'agent-badge ' + log.level}>{log.level}</span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                        <code>{log.tool_name}</code>
                        <time title={formatDateTime(log.created_at)}>{formatRelativeTime(log.created_at)}</time>
                      </div>
                      <p>{log.summary}</p>
                      <div className="agent-meta">
                        <Bot size={14} />{log.agent_name} · 影响 {log.affected_count} 项
                        {log.level === 'L2' && log.undo_token && (
                          undoneToken === log.undo_token ? <span className="ml-auto">已撤销</span> :
                            activeBatch === log && expiredToken !== log.undo_token && !loading && !error &&
                            <button className="fx-btn fx-outline ml-auto" disabled={busy} onClick={() => void undo(log)}>
                              {working === log.id ? <LoaderCircle size={14} className="animate-spin" /> : <Undo2 size={14} />}撤销
                            </button>
                        )}
                      </div>
                    </div>
                  </li>
                ))}
              </ol> : <div className="agent-empty"><Activity size={30} /><h3>还没有调用记录</h3><p>Agent 调用 MCP 工具后，记录会显示在这里。</p></div>
            )}
          </div>
        </section>
        {toast && <div role="status" className="agent-toast animate-modal">{toast}</div>}
      </div>
    </Dialog>
  )
}

const clients = { mcp_json: '通用 MCP JSON', claude_code_cli: 'Claude Code CLI', t3_code_json: 'T3 Code 配置' }

function Configuration({ status, onNotify }: { status: AgentStatusData; onNotify: Props['onNotify'] }) {
  const [client, setClient] = useState<keyof typeof clients>('mcp_json')
  const [copied, setCopied] = useState<keyof typeof clients>()
  const config = status.client_configs[client]
  useEffect(() => {
    if (!copied) return
    const timer = window.setTimeout(() => setCopied(undefined), 2000)
    return () => window.clearTimeout(timer)
  }, [copied])

  async function copy() {
    try {
      await navigator.clipboard.writeText(config)
      setCopied(client)
    } catch {
      onNotify('无法访问剪贴板，请选中下方配置手动复制')
    }
  }

  return <>
    <div className="agent-card agent-config">
      <div className="agent-service">
        <span><Monitor size={15} />{status.running_mode === 'desktop' ? '桌面独立版' : '开发模式'}</span>
        <span>{status.server_name} · {status.server_version}</span>
        <span>协议版本 {status.protocol_version}</span>
        <span><Database size={14} />索引数据库</span>
        <code>{status.db_path}</code>
      </div>
      <div className="agent-client">
        <div className="fx-options" role="group" aria-label="客户端配置">
          {(Object.keys(clients) as (keyof typeof clients)[]).map(key => (
            <button key={key} className="fx-btn" aria-pressed={client === key}
              onClick={() => setClient(key)}>{clients[key]}</button>
          ))}
        </div>
        <button className="fx-btn fx-main" onClick={copy} aria-live="polite">
          {copied === client ? <><Check size={14} />已复制</> : <><Copy size={14} />一键复制</>}
        </button>
      </div>
      <p className="fx-sub">
        {client === 'mcp_json' ? '适用于 Cursor / Antigravity / Claude Desktop，已有配置时请合并 mcpServers。'
          : client === 'claude_code_cli' ? '在本机终端执行以下命令，添加拾序 MCP 服务。'
          : '复制下方单条服务配置，添加到 T3 Code 的 MCP 服务列表。'}
      </p>
      <pre key={client} tabIndex={0} className="agent-code"><code>{config}</code></pre>
    </div>
    <h3 className="agent-tools-title"><Terminal size={16} />可用 MCP 工具 <span>{status.tools.length}</span></h3>
    <div className="agent-card agent-tools">
      {(Object.keys(levels) as (keyof typeof levels)[]).map(level => {
        const tools = status.tools.filter(tool => tool.level === level)
        return <details key={level}>
          <summary tabIndex={0}>
            <span className={'agent-badge ' + level}>{level}</span>
            {levels[level]}<span className="fx-sub ml-auto">{tools.length} 项</span><ChevronDown size={15} />
          </summary>
          {tools.map(tool => <div className="agent-tool" key={tool.name}>
            <div><strong>{tool.title}</strong><code>{tool.name}</code></div>
            <p className="fx-sub">{tool.description}</p>
          </div>)}
          {!tools.length && <p className="agent-tool fx-sub">此级别暂无可用工具</p>}
        </details>
      })}
    </div>
  </>
}
