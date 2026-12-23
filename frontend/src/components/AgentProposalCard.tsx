import { useState, type ReactNode } from 'react'
import { Bot, Check, CopyCheck, FolderPlus, LoaderCircle, NotebookPen, RotateCcw, Star, Tags } from 'lucide-react'
import { formatDateTime, formatRelativeTime } from '../utils'
import type { AgentProposal, ProposalAction } from './agentTypes'

export const proposalLabels = {
  all: '全部', pending: '待审批', applied: '已采纳', rejected: '已驳回', reverted: '已回滚',
}
export type ProposalFilter = keyof typeof proposalLabels
export type Decision = 'apply' | 'reject' | 'revert'

const icons = { tag: Tags, note: NotebookPen, star: Star, collection: FolderPlus, review_duplicates: CopyCheck }

function describe(action: ProposalAction): ReactNode {
  switch (action.type) {
    case 'tag':
      return <>
        为 {action.entry_ids.length} 项{{ add: '追加', remove: '移除', replace: '覆盖' }[action.mode ?? 'add']}标签
        {action.tag_names.map(name => <span className="agent-tag" key={name}>{name}</span>)}
      </>
    case 'note':
      return <>
        为 {action.entry_ids.length} 项{action.mode === 'append' ? '追加' : '写入并覆盖'}备注
        <blockquote>{action.note || (action.mode === 'append' ? '（空内容）' : '（清空备注）')}</blockquote>
      </>
    case 'star':
      return <>{action.starred ? '收藏' : '取消收藏'} {action.entry_ids.length} 项</>
    case 'collection':
      return <>
        新建智能合集「{action.name}」<span className="fx-sub">（同名时更新规则）</span>
        {action.description && <p className="fx-sub">{action.description}</p>}
        <details className="agent-rules">
          <summary tabIndex={0}>查看合集规则</summary>
          <pre>{JSON.stringify(action.rules, null, 2)}</pre>
        </details>
      </>
    case 'review_duplicates':
      return <>标记 {action.entry_ids.length} 个待复核重复文件
        {action.tag_name && <span className="agent-tag">{action.tag_name}</span>}
      </>
  }
}

export function revertSummary(restored?: number, removed?: number, skipped = 0) {
  return [
    '已回滚提案',
    restored != null && `恢复 ${restored} 项`,
    removed && `移除 ${removed} 个合集`,
    skipped > 0 && `另有 ${skipped} 项因冲突跳过，已保留后续修改`,
  ].filter(Boolean).join(' · ')
}

function ProposalResult({ proposal }: { proposal: AgentProposal }) {
  const { status, applied_result: result } = proposal
  if (status === 'pending') return null
  if (status === 'rejected') return <p>已驳回{result.rejected_reason && ' · ' + result.rejected_reason}</p>
  if (status === 'reverted') return <p>
    {revertSummary(result.reverted_entries, result.removed_collections, result.skipped_conflicts)}
  </p>
  return <div>
    <p>已执行 {result.applied_actions ?? proposal.actions.length} 个动作 · 影响 {result.affected_entries ?? 0} 项</p>
    {!!result.created_tags?.length && <p>新建标签 · {result.created_tags.join('、')}</p>}
    {!!result.created_collections?.length && <p>新建合集 · {result.created_collections.join('、')}</p>}
    <p className="agent-reason">回滚会恢复采纳前的状态，跳过有冲突的项目，保留后续修改。</p>
  </div>
}

interface Props {
  proposal: AgentProposal
  busy: boolean
  working: boolean
  onDecide: (id: number, decision: Decision, reason?: string) => void
}

export function AgentProposalCard({ proposal, busy, working, onDecide }: Props) {
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const { id, status, actions } = proposal
  return (
    <article className="agent-card agent-proposal">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3>{proposal.title}</h3>
          <div className="agent-meta">
            <Bot size={14} /> {proposal.agent_name}
            <span>·</span>
            <time title={formatDateTime(proposal.created_at)}>{formatRelativeTime(proposal.created_at)}</time>
          </div>
        </div>
        <span className={'agent-badge ' + status}>{proposalLabels[status]}</span>
      </div>
      {proposal.summary && <p className="agent-summary">{proposal.summary}</p>}
      <ol className="agent-actions">
        {actions.map((action, index) => {
          const Icon = icons[action.type]
          return (
            <li key={index}>
              <span className={'agent-glyph ' + action.type}><Icon size={15} /></span>
              <div className="min-w-0">
                {describe(action)}
                {action.reason && <p className="agent-reason">理由 · {action.reason}</p>}
              </div>
            </li>
          )
        })}
      </ol>
      <footer>
        {working && <LoaderCircle size={15} className="animate-spin" aria-label="处理中" />}
        {status === 'pending' ? rejecting ? (
          <form className="flex w-full flex-wrap items-center gap-2" onSubmit={e => {
            e.preventDefault()
            if (!busy) onDecide(id, 'reject', reason.trim() || undefined)
          }}>
            <input autoFocus maxLength={300} className="fx-field flex-1 basis-44" aria-label="驳回原因" placeholder="驳回原因（选填）"
              value={reason} disabled={busy} onChange={e => setReason(e.target.value)} />
            <button type="button" className="fx-btn" disabled={busy} onClick={() => setRejecting(false)}>取消</button>
            <button className="fx-btn fx-outline agent-reject" disabled={busy}>确认驳回</button>
          </form>
        ) : <>
          <span>{actions.length} 个整理动作</span>
          <div className="ml-auto flex gap-2">
            <button className="fx-btn fx-outline" disabled={busy} onClick={() => setRejecting(true)}>驳回</button>
            <button className="fx-btn fx-main" disabled={busy} onClick={() => onDecide(id, 'apply')}>
              <Check size={15} />一键采纳执行
            </button>
          </div>
        </> : <>
          <ProposalResult proposal={proposal} />
          {status === 'applied' && (
            <button className="fx-btn fx-outline ml-auto" disabled={busy} onClick={() => onDecide(id, 'revert')}>
              <RotateCcw size={14} />一键回滚
            </button>
          )}
        </>}
      </footer>
    </article>
  )
}
