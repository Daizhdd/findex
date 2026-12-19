import { useEffect, useMemo, useRef, useState } from 'react'
import { ChevronDown, Copy, Download, FolderOpen, Search, SearchX, ShieldCheck, X } from 'lucide-react'
import type { DuplicateGroup, EntryItem } from '../types'
import { formatBytes, formatDateTime } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import { downloadReport, searchGroups, type GroupMatch, type ReportScope } from './healthReport'

interface EntryActions {
  onSelectEntry: (entry: EntryItem) => void
  onRevealEntry: (entry: EntryItem) => void
}

interface Props extends EntryActions, ReportScope {
  groups: DuplicateGroup[]
}

const PAGE = 20
const VISIBLE_FILES = 6

function DuplicateCard({ group, files, onSelectEntry, onRevealEntry }: GroupMatch & EntryActions) {
  const [collapsed, setCollapsed] = useState(false)
  const [limit, setLimit] = useState(VISIBLE_FILES)
  return (
    <article className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
      <button type="button" onClick={() => setCollapsed(!collapsed)} aria-expanded={!collapsed}
        className="flex w-full items-center gap-2 rounded-xl px-3 py-2.5 text-left text-[12.5px] hover:bg-[var(--bg-hover)]/50">
        <ChevronDown size={15} className={`shrink-0 text-[var(--ink-muted)] transition-transform ${collapsed ? '-rotate-90' : ''}`} />
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-0.5">
          <span className="font-semibold">{files.length < group.count ? `匹配 ${files.length} / ${group.count} 份` : `${group.count} 份相同文件`}</span>
          <span className="text-[var(--ink-muted)]">单份 {formatBytes(group.size)}</span>
          <span className="font-mono-num hidden @min-[580px]:block text-[11px] text-[var(--ink-muted)]" title={group.hash}>
            {group.hash.slice(0, 10)}
          </span>
        </span>
        <span className="shrink-0 text-right text-[var(--amber)]">
          <span className="text-[11.5px] block @min-[430px]:inline">整组冗余 </span>
          <span className="font-mono-num font-semibold">{formatBytes(group.wasted_size)}</span>
        </span>
      </button>
      {!collapsed && (
        <div className="border-t border-[var(--border-subtle)] divide-y divide-[var(--border-subtle)]">
          {files.slice(0, limit).map(item => (
            <div key={item.id} className="flex items-center gap-2 px-3 py-2.5 last:rounded-b-xl hover:bg-[var(--bg-hover)]/40">
              <button type="button" onClick={() => onSelectEntry(item)} title={item.path}
                className="min-w-0 flex flex-1 items-center gap-2.5 text-left">
                <CategoryIcon category={item.category} className="hidden @min-[440px]:block size-4 shrink-0 text-[var(--ink-muted)]" />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[13px] font-medium">{item.name}</span>
                  <span className="block font-mono-num text-[11.5px] text-[var(--ink-muted)] break-all">{item.path}</span>
                </span>
                <span className="hidden @min-[650px]:block shrink-0 text-[12px] text-[var(--ink-muted)] tabular-nums">
                  {formatDateTime(item.mtime)}
                </span>
              </button>
              <button type="button" onClick={() => onRevealEntry(item)} title={`在文件管理器中定位 ${item.path}`}
                aria-label={`定位 ${item.path}`} className="shell-button border border-[var(--border-subtle)] text-[12px]">
                <FolderOpen size={14} />定位
              </button>
            </div>
          ))}
          {files.length > limit && (
            <button type="button" className="w-full py-2 text-[12px] text-[var(--accent)]"
              onClick={() => setLimit(limit + PAGE)}>显示更多路径（还有 {files.length - limit} 份）</button>
          )}
        </div>
      )}
    </article>
  )
}

export function HealthDuplicates({ groups, onSelectEntry, onRevealEntry, ...scope }: Props) {
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('wasted_size')
  const [limit, setLimit] = useState(PAGE)
  const [feedback, setFeedback] = useState('')
  const search = useRef<HTMLInputElement>(null)
  const matches = useMemo(() => searchGroups(groups, query, sort), [groups, query, sort])
  const count = matches.reduce((sum, match) => sum + match.files.length, 0)

  useEffect(() => {
    if (!feedback) return
    const timer = window.setTimeout(() => setFeedback(''), 3200)
    return () => window.clearTimeout(timer)
  }, [feedback])

  function filter(value: string) {
    setQuery(value)
    setLimit(PAGE)
    setFeedback('')
  }

  function clear() {
    filter('')
    search.current?.focus()
  }

  async function copyPaths() {
    try {
      const paths = matches.flatMap(match => match.files.map(item => `"${item.path}"`))
      await navigator.clipboard.writeText(paths.join('\r\n'))
      setFeedback(`已复制 ${paths.length} 条路径`)
    } catch {
      setFeedback('无法访问剪贴板，可导出 CSV 获取路径')
    }
  }

  function exportCsv() {
    try {
      downloadReport(matches, scope)
      setFeedback(`已请求下载 ${count} 条文件记录`)
    } catch {
      setFeedback('生成清单失败，请缩小筛选范围后重试')
    }
  }

  if (!groups.length) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-[13px] text-[var(--ink-secondary)]">
        <ShieldCheck size={17} className="shrink-0 text-[var(--forest)]" />
        {scope.coverage.checked_groups ? '本次核验范围内未发现内容相同的文件。' : '本次没有可核验的重复文件候选组。'}
      </div>
    )
  }

  return (
    <section aria-label="重复文件清单" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[15px] font-semibold">重复文件清单</h3>
        <div className="flex gap-2">
          <button type="button" className="shell-button border border-[var(--border-strong)]"
            onClick={copyPaths} disabled={!count} title={`复制全部 ${count} 条匹配路径，含折叠项`}>
            <Copy size={14} />复制路径
          </button>
          <button type="button" className="shell-button primary" onClick={exportCsv} disabled={!count}
            title={`导出全部 ${count} 条匹配记录，含完整路径与 SHA-256`}>
            <Download size={14} />导出 CSV
          </button>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <div className="flex min-w-0 flex-[1_1_180px] h-9 items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] pl-3 pr-1 focus-within:border-[var(--accent)] focus-within:ring-2 focus-within:ring-[var(--accent-ring)]">
          <Search size={15} className="shrink-0 text-[var(--ink-muted)]" />
          <input ref={search} aria-label="筛选重复文件" placeholder="筛选文件名或路径" autoComplete="off"
            className="min-w-0 flex-1 text-[13px] outline-none" value={query}
            onChange={e => filter(e.target.value)}
            onKeyDown={e => {
              if (e.key !== 'Escape' || e.nativeEvent.isComposing) return
              e.preventDefault()
              if (query) clear()
              else e.currentTarget.blur()
            }} />
          {query && <button type="button" className="shell-icon size-7" aria-label="清空文件筛选" onClick={clear}><X size={14} /></button>}
        </div>
        <select value={sort} onChange={e => { setSort(e.target.value); setLimit(PAGE) }} aria-label="重复组排序"
          className="h-9 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 text-[12.5px]">
          <option value="wasted_size">整组冗余从大到小</option>
          <option value="size">单份大小从大到小</option>
          <option value="count">组内份数从多到少</option>
        </select>
      </div>
      <div className="space-y-1 text-[12px] text-[var(--ink-muted)]">
        <div role="status" className="flex flex-wrap justify-between gap-1">
          <span>{query.trim() ? '匹配' : '共'} {matches.length} 组 · {count} 条路径{count > 0 && '，复制和导出包含所有匹配项'}</span>
          {feedback && <span className="font-medium text-[var(--accent)]">{feedback}</span>}
        </div>
        <p>按 SHA-256 核验。整组冗余按保留一份估算，硬链接等情况可能使实际可释放空间更少。</p>
      </div>
      {matches.length === 0 && (
        <div className="flex flex-wrap justify-center items-center gap-2 rounded-xl border border-dashed border-[var(--border-strong)] p-5 text-[13px]">
          <SearchX size={15} />没有匹配的文件
          <button type="button" onClick={clear} className="underline text-[var(--accent)]">清除筛选</button>
        </div>
      )}
      {matches.slice(0, limit).map(match => (
        <DuplicateCard key={match.group.hash + Boolean(query.trim())} {...match} onSelectEntry={onSelectEntry} onRevealEntry={onRevealEntry} />
      ))}
      {matches.length > limit && (
        <button type="button" className="shell-button w-full border border-[var(--border-strong)]"
          onClick={() => setLimit(limit + PAGE)}>显示更多重复组（还有 {matches.length - limit} 组）</button>
      )}
    </section>
  )
}
