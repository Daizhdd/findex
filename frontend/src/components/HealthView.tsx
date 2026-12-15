import { useEffect, useState } from 'react'
import {
  CopyCheck,
  FolderOpen,
  HardDrive,
  RefreshCw,
  ShieldCheck,
  Sparkles,
} from 'lucide-react'
import { api } from '../api'
import type { ActivityLog, EntryItem, HealthCheckupData } from '../types'
import { formatBytes, formatRelativeTime, PROJECT_TYPE_LABELS } from '../utils'
import { CategoryIcon } from './CategoryIcon'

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
  const [data, setData] = useState<HealthCheckupData | null>(null)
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
          if (!signal.aborted) setData(result)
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

  const reload = (full = false) => setRequest({ full, version: indexVersion })
  if (error) {
    return (
      <div role="alert" className="py-20 text-center text-[13px] text-[var(--crimson)]">
        体检未完成：{error}
        <button onClick={() => reload(request.full)} className="ml-3 underline cursor-pointer">重新体检</button>
      </div>
    )
  }
  if (loading || !data) {
    return (
      <div role="status" className="py-20 text-center text-[13px] text-[var(--ink-muted)]">
        正在用 SHA-256 核对{request.full ? '全部' : ''}候选文件，大文件可能需要较长时间...
      </div>
    )
  }

  const { checked_groups, truncated, skipped_files } = data.duplicate_check
  const stale = request.version !== indexVersion
  const maxLargeSize = data?.largest_files?.[0]?.size || 1

  return (
    <div className="space-y-6 max-w-6xl">
      {/* Top Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4 p-5 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11.5px] font-medium text-[var(--forest)] mb-1">
            <ShieldCheck className="w-4 h-4" />
            <span>100% 只读诊断 · 绝不擅自删除或移动任何文件</span>
          </div>
          <h2 className="font-display text-[20px] font-semibold text-[var(--ink-primary)]">
            无损档案体检报告
          </h2>
          <p className="text-[12.5px] text-[var(--ink-muted)] mt-0.5">
            精准比对内容哈希揪出重复文件，梳理大体积文件分布，并核对已受折叠保护的工程目录。
          </p>
        </div>
        <button
          onClick={() => reload()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 h-9 px-3.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] text-[12.5px] text-[var(--ink-primary)] cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>重新体检</span>
        </button>
      </div>

      <div role="status" className="space-y-1 text-[12.5px] text-[var(--ink-secondary)]">
        <p>本次检查了 {checked_groups} 组候选文件。仅比对索引内非空单文件，不含折叠工程内部。</p>
        {stale && <p className="text-[var(--amber)]">索引已有更新，请重新体检以查看最新结果。</p>}
        {truncated && (
          <p className="text-[var(--amber)]">
            仅检查了体积最大的 {checked_groups} 组，结果不代表全部目录。
            <button onClick={() => reload(true)} className="ml-2 cursor-pointer underline">
              核对全部候选（可能耗时较长）
            </button>
          </p>
        )}
        {skipped_files > 0 && (
          <p className="text-[var(--amber)]">
            {skipped_files} 个文件缺少指纹、无法读取或已发生变化，未计入结果。请同步目录后再试。
          </p>
        )}
      </div>

      {/* Summary Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="p-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="text-[12px] text-[var(--ink-muted)] flex items-center gap-1.5">
            <CopyCheck className="w-4 h-4 text-[var(--amber)]" />
            <span>完全重复文件组</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[24px] font-semibold text-[var(--ink-primary)]">
              {data?.duplicate_group_count ?? 0}
            </span>
            <span className="text-[12px] text-[var(--ink-muted)]">
              组 · 潜在冗余 {formatBytes(data?.total_wasted_size ?? 0)}
            </span>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="text-[12px] text-[var(--ink-muted)] flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-[var(--forest)]" />
            <span>受保护工程单元</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[24px] font-semibold text-[var(--ink-primary)]">
              {data?.protected_project_count ?? 0}
            </span>
            <span className="text-[12px] text-[var(--ink-muted)]">
              个完整目录免拆散
            </span>
          </div>
        </div>

        <div className="p-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="text-[12px] text-[var(--ink-muted)] flex items-center gap-1.5">
            <HardDrive className="w-4 h-4 text-[var(--accent)]" />
            <span>最大单文件</span>
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[24px] font-semibold text-[var(--ink-primary)]">
              {formatBytes(data?.largest_files?.[0]?.size ?? 0)}
            </span>
            <span className="text-[12px] text-[var(--ink-muted)] truncate">
              {data?.largest_files?.[0]?.name || '—'}
            </span>
          </div>
        </div>
      </div>

      {/* Exact Duplicates */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-[14px] font-semibold text-[var(--ink-primary)]">
            SHA-256 完全重复文件（点击定位后由你自主处理）
          </h3>
        </div>
        {(data?.duplicate_groups?.length ?? 0) === 0 ? (
          <div className="p-6 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[13px] text-[var(--ink-muted)] flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[var(--forest)]" />
            <span>本次已核实的文件中未发现内容完全相同的副本。</span>
          </div>
        ) : (
          <div className="space-y-3">
            {data!.duplicate_groups.map((grp) => (
              <div
                key={grp.hash}
                className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden"
              >
                <div className="px-4 py-2.5 bg-[var(--bg-canvas)] border-b border-[var(--border-subtle)] flex items-center justify-between text-[12px]">
                  <span className="font-medium text-[var(--ink-primary)]">
                    {grp.count} 份相同副本 · 单份 {formatBytes(grp.size)}
                  </span>
                  <span className="font-mono-num text-[var(--amber)] font-medium">
                    潜在冗余 {formatBytes(grp.wasted_size)}
                  </span>
                </div>
                <div className="divide-y divide-[var(--border-subtle)]">
                  {grp.items.map((item) => (
                    <div
                      key={item.id}
                      className="px-4 py-2.5 flex items-center justify-between gap-3 hover:bg-[var(--bg-hover)]/40 transition-colors"
                    >
                      <button
                        onClick={() => onSelectEntry(item)}
                        className="min-w-0 text-left flex-1 cursor-pointer"
                      >
                        <div className="text-[13px] font-medium text-[var(--ink-primary)] truncate">
                          {item.name}
                        </div>
                        <div className="text-[11px] font-mono-num text-[var(--ink-muted)] truncate">
                          {item.path}
                        </div>
                      </button>
                      <button
                        onClick={() => onRevealEntry(item)}
                        className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)] text-[11.5px] text-[var(--ink-secondary)] cursor-pointer"
                      >
                        <FolderOpen className="w-3 h-3" />
                        <span>定位</span>
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Two-Column: Largest Files & Protected Projects */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)]">
              大体积文件 Top 20
            </h3>
            <span className="text-[11px] text-[var(--ink-muted)]">仅统计散落单文件</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[380px] overflow-y-auto">
            {(data?.largest_files || []).map((f) => {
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
              受保护工程 & 最近同步动态
            </h3>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[200px] overflow-y-auto">
            {(data?.protected_projects || []).length === 0 ? (
              <div className="p-4 text-[12.5px] text-[var(--ink-muted)]">
                暂未检测到独立工程目录
              </div>
            ) : (
              (data?.protected_projects || []).map((p) => (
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
          <div className="px-4 py-2 bg-[var(--bg-canvas)] border-y border-[var(--border-subtle)] text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            最近索引与实时监听日志
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[150px] overflow-y-auto flex-1">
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
