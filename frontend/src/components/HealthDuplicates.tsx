import { useEffect, useId, useMemo, useRef, useState } from 'react'
import { ChevronDown, Copy, Download, FolderOpen, Search, SearchX, ShieldCheck, X } from 'lucide-react'
import type { DuplicateGroup, EntryItem } from '../types'
import { formatBytes, formatDateTime } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import {
  downloadReport,
  formatMatchedPaths,
  getOtherGroupFiles,
  normalizeSearchTerm,
  searchGroups,
  splitPathHighlight,
  type GroupMatch,
  type ReportScope,
} from './healthReport'

interface EntryActions {
  onSelectEntry: (entry: EntryItem) => void
  onRevealEntry: (entry: EntryItem) => void
}

interface Props extends EntryActions, ReportScope {
  groups: DuplicateGroup[]
}

const PAGE = 20
const VISIBLE_FILES = 6

function HighlightedText({ text, term }: { text: string; term: string }) {
  const segments = splitPathHighlight(text, term)
  if (segments.length === 1 && !segments[0].match) return <>{text}</>
  return (
    <>
      {segments.map((segment, index) =>
        segment.match ? (
          <mark
            key={index}
            className="rounded-[2px] bg-[var(--accent-ring)] font-semibold text-[var(--ink-primary)]"
          >
            {segment.text}
          </mark>
        ) : (
          <span key={index}>{segment.text}</span>
        ),
      )}
    </>
  )
}

function FileRow({
  item,
  term,
  variant,
  roundedBottom,
  onSelectEntry,
  onRevealEntry,
}: {
  item: EntryItem
  term: string
  variant: 'default' | 'matched' | 'peer'
  roundedBottom?: boolean
} & EntryActions) {
  const highlightTerm = variant === 'peer' ? '' : term
  const rowTone =
    variant === 'matched'
      ? 'bg-[var(--accent-soft)]/40 shadow-[inset_3px_0_0_var(--accent)] hover:bg-[var(--accent-soft)]/65'
      : variant === 'peer'
        ? 'bg-[var(--bg-canvas)]/60 hover:bg-[var(--bg-hover)]/45'
        : 'hover:bg-[var(--bg-hover)]/40'

  return (
    <div className={`flex items-center gap-2 px-3 py-2.5 ${rowTone} ${roundedBottom ? 'rounded-b-xl' : ''}`}>
      <button
        type="button"
        onClick={() => onSelectEntry(item)}
        title={item.path}
        className="min-w-0 flex flex-1 items-center gap-2.5 text-left"
      >
        <CategoryIcon category={item.category} className="hidden @min-[440px]:block size-4 shrink-0 text-[var(--ink-muted)]" />
        <span className="min-w-0 flex-1">
          <span className="flex min-w-0 items-center gap-1.5">
            <span className={`truncate text-[13px] font-medium ${variant === 'peer' ? 'text-[var(--ink-secondary)]' : ''}`}>
              <HighlightedText text={item.name} term={highlightTerm} />
            </span>
            {variant === 'matched' && (
              <span className="shrink-0 rounded px-1.5 py-0.5 text-[10.5px] font-medium leading-none bg-[var(--accent-soft)] text-[var(--accent)]">
                匹配
              </span>
            )}
            {variant === 'peer' && (
              <span className="shrink-0 rounded px-1.5 py-0.5 text-[10.5px] font-medium leading-none bg-[var(--bg-hover)] text-[var(--ink-muted)]">
                未匹配
              </span>
            )}
          </span>
          <span className="block font-mono-num text-[11.5px] text-[var(--ink-muted)] break-all">
            <HighlightedText text={item.path} term={highlightTerm} />
          </span>
        </span>
        <span className="hidden @min-[650px]:block shrink-0 text-[12px] text-[var(--ink-muted)] tabular-nums">
          {formatDateTime(item.mtime)}
        </span>
      </button>
      <button
        type="button"
        onClick={() => onRevealEntry(item)}
        title={`在文件管理器中定位 ${item.path}`}
        aria-label={`定位 ${item.path}`}
        className="shell-button border border-[var(--border-subtle)] text-[12px]"
      >
        <FolderOpen size={14} aria-hidden="true" />
        <span className="hidden @min-[360px]:inline">定位</span>
      </button>
    </div>
  )
}

function DuplicateCard({
  group,
  files,
  searchTerm,
  onSelectEntry,
  onRevealEntry,
}: GroupMatch & EntryActions & { searchTerm: string }) {
  const [collapsed, setCollapsed] = useState(false)
  const [matchedLimit, setMatchedLimit] = useState(VISIBLE_FILES)
  const [showPeers, setShowPeers] = useState(false)
  const [peerLimit, setPeerLimit] = useState(VISIBLE_FILES)
  const peerToggleRef = useRef<HTMLButtonElement>(null)
  const bodyId = useId()
  const peersId = useId()

  const hasFilter = Boolean(searchTerm)
  const otherFiles = useMemo(
    () => (hasFilter ? getOtherGroupFiles({ group, files }) : []),
    [hasFilter, group, files],
  )
  const hasOtherCopies = otherFiles.length > 0
  const visibleFiles = files.slice(0, matchedLimit)
  const hasMoreFiles = files.length > matchedLimit
  const visiblePeers = otherFiles.slice(0, peerLimit)
  const hasMorePeers = otherFiles.length > peerLimit
  const showBottomCollapse = visiblePeers.length >= VISIBLE_FILES

  const groupHeading = !hasFilter
    ? `${group.count} 份相同文件`
    : files.length < group.count
      ? `匹配 ${files.length} / ${group.count} 份`
      : `全部 ${group.count} 份匹配`

  function togglePeers() {
    if (showPeers) {
      setShowPeers(false)
      setPeerLimit(VISIBLE_FILES)
    } else {
      setShowPeers(true)
    }
  }

  function collapsePeersAndFocus() {
    setShowPeers(false)
    setPeerLimit(VISIBLE_FILES)
    peerToggleRef.current?.focus()
  }

  return (
    <article className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
      <button
        type="button"
        onClick={() => setCollapsed(!collapsed)}
        aria-expanded={!collapsed}
        aria-controls={bodyId}
        className={`flex w-full items-center gap-2 px-3 py-2.5 text-left text-[12.5px] hover:bg-[var(--bg-hover)]/50 ${collapsed ? 'rounded-xl' : 'rounded-t-xl'}`}
      >
        <ChevronDown
          size={15}
          aria-hidden="true"
          className={`shrink-0 text-[var(--ink-muted)] transition-transform ${collapsed ? '-rotate-90' : ''}`}
        />
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-0.5">
          <span className="font-semibold">{groupHeading}</span>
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
        <div id={bodyId} className="border-t border-[var(--border-subtle)] divide-y divide-[var(--border-subtle)]">
          {visibleFiles.map((item, idx) => (
            <FileRow
              key={item.id}
              item={item}
              term={searchTerm}
              variant={hasOtherCopies ? 'matched' : 'default'}
              roundedBottom={!hasMoreFiles && !hasOtherCopies && idx === visibleFiles.length - 1}
              onSelectEntry={onSelectEntry}
              onRevealEntry={onRevealEntry}
            />
          ))}
          {hasMoreFiles && (
            <button
              type="button"
              className={`w-full py-2 text-[12px] text-[var(--accent)] hover:bg-[var(--bg-hover)]/40 ${!hasOtherCopies ? 'rounded-b-xl' : ''}`}
              onClick={() => setMatchedLimit(matchedLimit + PAGE)}
            >
              显示更多{hasFilter ? '匹配' : ''}路径（还有 {files.length - matchedLimit} 份）
            </button>
          )}
          {hasOtherCopies && (
            <div className="rounded-b-xl bg-[var(--bg-canvas)]/45">
              <div className={`flex flex-wrap items-center justify-between gap-x-3 gap-y-1 px-3 py-2 text-[12px] ${showPeers ? '' : 'rounded-b-xl'}`}>
                <button
                  ref={peerToggleRef}
                  type="button"
                  onClick={togglePeers}
                  aria-expanded={showPeers}
                  aria-controls={peersId}
                  className="inline-flex min-h-7 items-center gap-1.5 rounded-md px-1.5 py-0.5 -ml-1.5 font-medium text-[var(--accent)] hover:bg-[var(--accent-soft)] transition-colors"
                >
                  <ChevronDown
                    size={14}
                    aria-hidden="true"
                    className={`shrink-0 transition-transform ${showPeers ? '' : '-rotate-90'}`}
                  />
                  <span>
                    {showPeers
                      ? `收起同组其余 ${otherFiles.length} 份路径`
                      : `展开对照同组其余 ${otherFiles.length} 份路径`}
                  </span>
                </button>
                <span className="text-[11.5px] text-[var(--ink-muted)]">
                  仅作对照，不计入复制与导出
                </span>
              </div>
              {showPeers && (
                <div
                  id={peersId}
                  role="region"
                  aria-label={`同组其余 ${otherFiles.length} 份未匹配路径`}
                  className="border-t border-[var(--border-subtle)] divide-y divide-[var(--border-subtle)]"
                >
                  {visiblePeers.map((item, idx) => (
                    <FileRow
                      key={item.id}
                      item={item}
                      term=""
                      variant="peer"
                      roundedBottom={!hasMorePeers && !showBottomCollapse && idx === visiblePeers.length - 1}
                      onSelectEntry={onSelectEntry}
                      onRevealEntry={onRevealEntry}
                    />
                  ))}
                  {hasMorePeers && (
                    <button
                      type="button"
                      className={`w-full py-2 text-[12px] text-[var(--accent)] hover:bg-[var(--bg-hover)]/40 ${!showBottomCollapse ? 'rounded-b-xl' : ''}`}
                      onClick={() => setPeerLimit(peerLimit + PAGE)}
                    >
                      显示更多同组路径（还有 {otherFiles.length - peerLimit} 份）
                    </button>
                  )}
                  {showBottomCollapse && (
                    <button
                      type="button"
                      className="w-full rounded-b-xl py-2 text-[12px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]/40"
                      onClick={collapsePeersAndFocus}
                    >
                      收起同组其余 {otherFiles.length} 份路径
                    </button>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </article>
  )
}

function GroupList({ matches, searchTerm, ...actions }: EntryActions & { matches: GroupMatch[]; searchTerm: string }) {
  const [limit, setLimit] = useState(PAGE)
  return (
    <>
      {matches.slice(0, limit).map(match => (
        <DuplicateCard key={match.group.hash} {...match} searchTerm={searchTerm} {...actions} />
      ))}
      {matches.length > limit && (
        <button type="button" className="shell-button w-full border border-[var(--border-strong)]"
          onClick={() => setLimit(n => n + PAGE)}>
          显示更多重复组（还有 {matches.length - limit} 组）
        </button>
      )}
    </>
  )
}

export function HealthDuplicates({ groups, onSelectEntry, onRevealEntry, ...scope }: Props) {
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState('wasted_size')
  const [feedback, setFeedback] = useState('')
  const search = useRef<HTMLInputElement>(null)
  const searchTerm = useMemo(() => normalizeSearchTerm(query), [query])
  const hasFilter = Boolean(searchTerm)
  const matches = useMemo(() => searchGroups(groups, query, sort), [groups, query, sort])
  const count = useMemo(() => matches.reduce((sum, match) => sum + match.files.length, 0), [matches])
  const hasPartialGroups = useMemo(
    () => hasFilter && matches.some(match => match.files.length < match.group.items.length),
    [hasFilter, matches],
  )
  const resetKey = `${scope.completedAt}:${sort}:${searchTerm}`

  useEffect(() => {
    if (!feedback) return
    const timer = window.setTimeout(() => setFeedback(''), 3200)
    return () => window.clearTimeout(timer)
  }, [feedback])

  function filter(value: string) {
    setQuery(value)
    setFeedback('')
  }

  function changeSort(value: string) {
    setSort(value)
    setFeedback('')
  }

  function clear() {
    filter('')
    search.current?.focus()
  }

  async function copyPaths() {
    try {
      const text = formatMatchedPaths(matches)
      await navigator.clipboard.writeText(text)
      setFeedback(hasFilter ? `已复制 ${count} 条匹配路径` : `已复制 ${count} 条路径`)
    } catch {
      setFeedback('无法访问剪贴板，可导出 CSV 获取路径')
    }
  }

  function exportCsv() {
    try {
      downloadReport(matches, scope)
      setFeedback(hasFilter ? `已请求下载 ${count} 条匹配记录` : `已请求下载 ${count} 条文件记录`)
    } catch {
      setFeedback('生成清单失败，请缩小筛选范围后重试')
    }
  }

  if (!groups.length) {
    return (
      <div className="flex items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 text-[13px] text-[var(--ink-secondary)]">
        <ShieldCheck size={17} aria-hidden="true" className="shrink-0 text-[var(--forest)]" />
        {scope.coverage.checked_groups ? '本次核验范围内未发现内容相同的文件。' : '本次没有可核验的重复文件候选组。'}
      </div>
    )
  }

  return (
    <section aria-label="重复文件清单" className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[15px] font-semibold">重复文件清单</h3>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="shell-button border border-[var(--border-strong)]"
            onClick={copyPaths}
            disabled={!count}
            title={
              hasFilter
                ? `仅复制 ${count} 条匹配路径（不含展开对照的未匹配副本）`
                : `复制全部 ${count} 条路径，含折叠项`
            }
          >
            <Copy size={14} aria-hidden="true" />
            {hasFilter ? '复制匹配路径' : '复制路径'}
          </button>
          <button
            type="button"
            className="shell-button primary"
            onClick={exportCsv}
            disabled={!count}
            title={
              hasFilter
                ? `仅导出 ${count} 条匹配记录（不含展开对照的未匹配副本），含完整路径与 SHA-256`
                : `导出全部 ${count} 条记录，含完整路径与 SHA-256`
            }
          >
            <Download size={14} aria-hidden="true" />
            {hasFilter ? '导出匹配 CSV' : '导出 CSV'}
          </button>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <div className="flex min-w-0 flex-[1_1_180px] h-9 items-center gap-2 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] pl-3 pr-1 focus-within:border-[var(--accent)] focus-within:ring-2 focus-within:ring-[var(--accent-ring)]">
          <Search size={15} aria-hidden="true" className="shrink-0 text-[var(--ink-muted)]" />
          <input
            ref={search}
            aria-label="筛选重复文件"
            placeholder="筛选文件名或路径"
            autoComplete="off"
            className="min-w-0 flex-1 text-[13px] outline-none"
            value={query}
            onChange={e => filter(e.target.value)}
            onKeyDown={e => {
              if (e.key !== 'Escape' || e.nativeEvent.isComposing) return
              e.preventDefault()
              if (query) clear()
              else e.currentTarget.blur()
            }}
          />
          {query && (
            <button type="button" className="shell-icon size-7" aria-label="清空文件筛选" onClick={clear}>
              <X size={14} aria-hidden="true" />
            </button>
          )}
        </div>
        <select
          value={sort}
          onChange={e => changeSort(e.target.value)}
          aria-label="重复组排序"
          className="h-9 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2 text-[12.5px]"
        >
          <option value="wasted_size">整组冗余从大到小</option>
          <option value="size">单份大小从大到小</option>
          <option value="count">组内份数从多到少</option>
        </select>
      </div>
      <div className="space-y-1 text-[12px] text-[var(--ink-muted)]">
        <div role="status" className="flex flex-wrap justify-between gap-1">
          <span>
            {hasFilter ? '匹配' : '共'} {matches.length} 组 · {count} 条路径
            {count > 0 &&
              (hasPartialGroups
                ? '，复制和导出仅含匹配项（不含展开对照的其他副本）'
                : hasFilter
                  ? '，复制和导出仅含当前匹配项'
                  : '，复制和导出包含全部路径')}
          </span>
          {feedback && <span className="font-medium text-[var(--accent)]">{feedback}</span>}
        </div>
        <p>按 SHA-256 核验。整组冗余按保留一份估算，硬链接等情况可能使实际可释放空间更少。</p>
      </div>
      {matches.length === 0 && (
        <div className="flex flex-wrap justify-center items-center gap-2 rounded-xl border border-dashed border-[var(--border-strong)] p-5 text-[13px]">
          <SearchX size={15} aria-hidden="true" />
          没有匹配的文件
          <button type="button" onClick={clear} className="underline text-[var(--accent)]">
            清除筛选
          </button>
        </div>
      )}
      <GroupList key={resetKey} matches={matches} searchTerm={searchTerm}
        onSelectEntry={onSelectEntry} onRevealEntry={onRevealEntry} />
    </section>
  )
}
