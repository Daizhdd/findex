import { useEffect, useState } from 'react'
import {
  CopyCheck,
  HardDrive,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react'
import { api } from '../api'
import type { ActivityLog, EntryItem, HealthCheckupData } from '../types'
import { formatBytes, formatDateTime, formatRelativeTime, PROJECT_TYPE_LABELS } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import { HealthDuplicates } from './HealthDuplicates'

interface HealthViewProps {
  activities: ActivityLog[]
  indexVersion: string | null
  onSelectEntry: (entry: EntryItem) => void
  onRevealEntry: (entry: EntryItem) => void
}

export function HealthView({
  activities,
  indexVersion,
  onSelectEntry,
  onRevealEntry,
}: HealthViewProps) {
  const [report, setReport] = useState<{
    data: HealthCheckupData
    version: string | null
    completedAt: number
  } | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [request, setRequest] = useState({ full: false, version: indexVersion })

  // A full pass can be expensive. Mark a stale report instead of starting
  // another disk-intensive check every time a watcher event fires.
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setLoading(true)
    setError('')
    const start = setTimeout(() => {
      api.getHealthCheckup(request.full, signal)
        .then((result) => {
          if (!signal.aborted) setReport({ data: result, version: request.version, completedAt: Date.now() / 1000 })
        })
        .catch((err) => {
          if (!signal.aborted) setError(err instanceof Error ? err.message : '无法读取体检结果')
        })
        .finally(() => {
          if (!signal.aborted) setLoading(false)
        })
    }, 0)
    return () => {
      clearTimeout(start)
      controller.abort()
    }
  }, [request])

  const reload = (full = request.full) => setRequest({ full, version: indexVersion })
  const progress = (
    <div role="status" className="flex justify-center items-center gap-2 text-[13px] text-[var(--ink-secondary)]">
      <LoaderCircle className="size-4 shrink-0 animate-spin text-[var(--accent)]" />
      正在核对{request.full ? '全部' : ''}候选文件，较大的文件可能需要更多时间。
    </div>
  )
  if (!report && error) {
    return (
      <div role="alert" className="py-20 text-center text-[13px] text-[var(--crimson)]">
        体检未完成：{error}
        <button onClick={() => reload(request.full)} className="ml-3 underline cursor-pointer">重新体检</button>
      </div>
    )
  }
  if (!report) return <div className="py-20">{progress}</div>

  const { data, completedAt } = report
  const { checked_groups, truncated, skipped_files } = data.duplicate_check
  const stale = report.version !== indexVersion
  const partial = truncated || skipped_files > 0
  const maxLargeSize = data.largest_files[0]?.size || 1

  return (
    <div className="@container space-y-5 max-w-6xl">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className="flex items-center gap-1.5 text-[13px] font-medium text-[var(--forest)]">
              <ShieldCheck size={16} />只读检查
            </span>
            <span className={`rounded-md px-2 py-1 text-[12px] font-medium ${partial || stale
              ? 'bg-[var(--amber-soft)] text-[var(--amber)]' : 'bg-[var(--forest-soft)] text-[var(--forest)]'}`}>
              {stale ? '索引已更新' : partial ? '部分核验' : '候选核验完成'}
            </span>
          </div>
          <button onClick={() => reload()} disabled={loading}
            className="shell-button border border-[var(--border-strong)] bg-[var(--bg-surface)]">
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            {loading ? '核验中' : error ? '重试' : request.full ? '全量复查' : '重新体检'}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-[var(--ink-muted)]">
          <span>{formatDateTime(completedAt)} · 核对 {checked_groups} 组候选</span>
          <span>仅含索引内非空单文件，不含折叠工程内部。</span>
        </div>
        {loading && <div className="py-2">{progress}</div>}
        {error && <p role="alert" className="text-[13px] text-[var(--crimson)]">核验失败，保留上次报告。{error}</p>}
        {(partial || stale) && (
          <div role="status" className="space-y-1 rounded-lg px-3 py-2 text-[12.5px] leading-5 bg-[var(--amber-soft)] text-[var(--amber)]">
            {stale && <p>请重新核验以查看最新结果。</p>}
            {truncated && (
              <p>仅检查了体积最大的 {checked_groups} 组候选。
                <button disabled={loading} onClick={() => reload(true)} className="font-medium underline underline-offset-2 disabled:opacity-50">
                  核对全部候选（可能耗时较长）
                </button>
              </p>
            )}
            {skipped_files > 0 && <p>{skipped_files} 个文件缺少指纹、无法读取或已变化，未计入结果。请同步目录后再试。</p>}
          </div>
        )}
      </header>

      {/* Summary Metrics */}
      <div className="grid grid-cols-2 @min-[720px]:grid-cols-3 gap-2 @min-[720px]:gap-4">
        <div className="col-span-2 @min-[720px]:col-span-1 p-3.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="text-[12px] text-[var(--ink-muted)] flex items-center gap-1.5">
            <CopyCheck className="w-4 h-4 text-[var(--amber)]" />
            <span>内容相同的文件</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[24px] font-semibold text-[var(--ink-primary)]">
              {data.duplicate_group_count}
            </span>
            <span className="text-[12px] text-[var(--ink-muted)]">
              组 · 潜在冗余 {formatBytes(data.total_wasted_size)}
            </span>
          </div>
        </div>

        <div className="p-3.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="text-[12px] text-[var(--ink-muted)] flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-[var(--forest)]" />
            <span>受保护工程</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[24px] font-semibold text-[var(--ink-primary)]">
              {data.protected_project_count}
            </span>
            <span className="text-[12px] text-[var(--ink-muted)]">
              个
            </span>
          </div>
        </div>

        <div className="p-3.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="text-[12px] text-[var(--ink-muted)] flex items-center gap-1.5">
            <HardDrive className="w-4 h-4 text-[var(--accent)]" />
            <span>最大单文件</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="shrink-0 font-mono-num text-[19px] @min-[500px]:text-[24px] font-semibold text-[var(--ink-primary)]">
              {formatBytes(data.largest_files[0]?.size ?? 0)}
            </span>
            <span className="hidden @min-[500px]:block text-[12px] text-[var(--ink-muted)] truncate" title={data.largest_files[0]?.name}>
              {data.largest_files[0]?.name || '—'}
            </span>
          </div>
        </div>
      </div>

      <HealthDuplicates
        groups={data.duplicate_groups}
        coverage={data.duplicate_check}
        completedAt={completedAt}
        stale={stale}
        onSelectEntry={onSelectEntry}
        onRevealEntry={onRevealEntry}
      />

      {/* Two-Column: Largest Files & Protected Projects */}
      <div className="grid grid-cols-1 @min-[720px]:grid-cols-2 gap-5">
        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)]">
              大体积文件 Top 20
            </h3>
            <span className="text-[11px] text-[var(--ink-muted)]">仅统计散落单文件</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[380px] overflow-y-auto">
            {!data.largest_files.length && <p className="p-4 text-[12.5px] text-[var(--ink-muted)]">暂无可显示的单文件</p>}
            {data.largest_files.map((f) => {
              const pct = Math.max(4, Math.round((f.size / maxLargeSize) * 100))
              return (
                <button
                  key={f.id}
                  onClick={() => onSelectEntry(f)}
                  className="w-full px-4 py-2.5 text-left hover:bg-[var(--bg-hover)]/50 transition-colors cursor-pointer"
                >
                  <div className="flex items-center justify-between gap-2 text-[12.5px]">
                    <span className="flex items-center gap-2 min-w-0 text-[var(--ink-primary)]">
                      <CategoryIcon category={f.category} className="w-3.5 h-3.5 shrink-0 opacity-75" />
                      <span className="truncate font-medium">{f.name}</span>
                    </span>
                    <span className="font-mono-num text-[12px] text-[var(--ink-secondary)] shrink-0">
                      {formatBytes(f.size)}
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[var(--accent)]/75"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </button>
              )
            })}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden flex flex-col">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)]">
              受保护工程与同步记录
            </h3>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[200px] overflow-y-auto">
            {data.protected_projects.length === 0 ? (
              <div className="p-4 text-[12.5px] text-[var(--ink-muted)]">
                暂未检测到独立工程目录
              </div>
            ) : (
              data.protected_projects.map((p) => (
                <button
                  key={p.id}
                  onClick={() => onSelectEntry(p)}
                  className="w-full px-4 py-2.5 text-left hover:bg-[var(--bg-hover)]/50 transition-colors flex items-center justify-between gap-2 cursor-pointer"
                >
                  <div className="min-w-0">
                    <div className="text-[12.5px] font-medium text-[var(--ink-primary)] truncate">
                      {p.name}
                    </div>
                    <div className="text-[11px] text-[var(--forest)]">
                      {PROJECT_TYPE_LABELS[p.project_type] || p.project_type} · {p.project_file_count} 内部文件
                    </div>
                  </div>
                  <span className="font-mono-num text-[11.5px] text-[var(--ink-muted)] shrink-0">
                    {formatBytes(p.size)}
                  </span>
                </button>
              ))
            )}
          </div>
          {data.protected_projects.length < data.protected_project_count && (
            <p className="px-4 py-2 text-[12px] text-[var(--ink-muted)]">仅展示体积最大的 {data.protected_projects.length} 个工程</p>
          )}
          <div className="px-4 py-2 bg-[var(--bg-canvas)] border-y border-[var(--border-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            最近索引与实时监听日志
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[150px] overflow-y-auto flex-1">
            {!activities.length && <p className="p-4 text-[12.5px] text-[var(--ink-muted)]">暂无同步记录</p>}
            {activities.slice(0, 8).map((act) => (
              <div key={act.id} className="px-4 py-2 flex items-center justify-between gap-2 text-[12px]">
                <span className="text-[var(--ink-secondary)] truncate">{act.message}</span>
                <span className="font-mono-num text-[11px] text-[var(--ink-muted)] shrink-0">
                  {formatRelativeTime(act.created_at)}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
