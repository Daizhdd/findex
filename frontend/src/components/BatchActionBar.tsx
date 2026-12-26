import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowLeftRight,
  Check,
  CheckCheck,
  ChevronUp,
  Copy,
  FolderOutput,
  Loader2,
  Plus,
  Search,
  Sparkles,
  NotebookPen,
  Star,
  StarOff,
  Tag as TagIcon,
  X,
} from 'lucide-react'
import type { TagItem } from '../types'

export type BatchTagMode = 'add' | 'remove' | 'replace'

export interface BatchActionBarProps {
  onNotes: (ids: number[]) => void
  onSelectMatches: () => void
  totalMatches: number
  selectedVisible: number
  onAnalyze: (ids: number[]) => void
  selectedIds: number[]
  selectedCount: number
  totalVisibleCount: number
  allTags: TagItem[]
  isBusy?: boolean
  busyAction?: 'star' | 'unstar' | 'tags' | 'export' | null
  allSelectedStarred?: boolean
  someSelectedStarred?: boolean
  onSelectAll: () => void
  onInvertSelection: () => void
  onCopyPaths: () => void
  onClearSelection: () => void
  onBatchStar: (ids: number[], starred: boolean) => Promise<void> | void
  onBatchTags: (ids: number[], tagIds: number[], mode: BatchTagMode) => Promise<void> | void
  onCreateTag?: (name: string, color: string) => Promise<TagItem>
  onExportMirror: (ids: number[]) => void
  onNotify?: (msg: string) => void
}

const TAG_PALETTE = ['#C5522D', '#2D7554', '#2B6294', '#B27816', '#784B88', '#5A564D']

const MODE_OPTIONS: {
  value: BatchTagMode
  label: string
  hint: string
}[] = [
  { value: 'add', label: '追加标签', hint: '为所选项新增勾选标签，保留原有标签' },
  { value: 'remove', label: '移除标签', hint: '从所选项移除勾选标签，保留其他标签' },
  { value: 'replace', label: '覆盖标签', hint: '将所选项的标签完全替换为勾选标签' },
]

export function BatchActionBar({
  onNotes, onSelectMatches, totalMatches, selectedVisible,
  onAnalyze,
  selectedIds,
  selectedCount,
  totalVisibleCount,
  allTags,
  isBusy = false,
  busyAction = null,
  allSelectedStarred = false,
  someSelectedStarred = false,
  onSelectAll,
  onInvertSelection,
  onCopyPaths,
  onClearSelection,
  onBatchStar,
  onBatchTags,
  onCreateTag,
  onExportMirror,
  onNotify,
}: BatchActionBarProps) {
  const [tagOpen, setTagOpen] = useState(false)
  const [tagMode, setTagMode] = useState<BatchTagMode>('add')
  const [pickedTagIds, setPickedTagIds] = useState<Set<number>>(() => new Set())
  const [tagSearch, setTagSearch] = useState('')
  const [newTagName, setNewTagName] = useState('')
  const [newTagColor, setNewTagColor] = useState(TAG_PALETTE[0])
  const [creatingTag, setCreatingTag] = useState(false)
  const [tagError, setTagError] = useState('')
  const [localBusy, setLocalBusy] = useState<'star' | 'unstar' | 'tags' | null>(null)

  const popoverWrapperRef = useRef<HTMLDivElement>(null)
  const newTagInputRef = useRef<HTMLInputElement>(null)

  const activeBusy = busyAction ?? localBusy
  const tooMany = selectedCount > 5000
  const disabled = tooMany || isBusy || localBusy !== null || creatingTag

  // 当选择清空时自动收起打标浮层
  useEffect(() => {
    if (selectedCount === 0) {
      setTagOpen(false)
      setTagError('')
      setTagMode('add')
      setPickedTagIds((ids) => ids.size ? new Set() : ids)
      setTagSearch('')
      setNewTagName('')
    }
  }, [selectedCount, tagOpen])

  // 点击外部或按 Esc 收起打标浮层（阻止冒泡，避免误清空多选）
  useEffect(() => {
    if (!tagOpen) return

    const handlePointerDown = (e: MouseEvent) => {
      if (popoverWrapperRef.current && !popoverWrapperRef.current.contains(e.target as Node)) {
        setTagOpen(false)
        setTagError('')
      }
    }

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation()
        setTagOpen(false)
        setTagError('')
      }
    }

    document.addEventListener('mousedown', handlePointerDown)
    window.addEventListener('keydown', handleKeyDown, true)
    return () => {
      document.removeEventListener('mousedown', handlePointerDown)
      window.removeEventListener('keydown', handleKeyDown, true)
    }
  }, [tagOpen])

  const filteredTags = useMemo(() => {
    const q = tagSearch.trim().toLowerCase()
    if (!q) return allTags
    return allTags.filter((t) => t.name.toLowerCase().includes(q))
  }, [allTags, tagSearch])

  if (selectedCount <= 0) return null

  const isAllSelected = totalVisibleCount > 0 && selectedVisible === totalVisibleCount
  const pickedCount = pickedTagIds.size
  const canApplyTags = !disabled && pickedCount <= 200 && (tagMode === 'replace' || pickedCount > 0)

  const togglePickedTag = (tagId: number) => {
    setPickedTagIds((prev) => {
      const next = new Set(prev)
      if (next.has(tagId)) next.delete(tagId)
      else next.add(tagId)
      return next
    })
  }

  const handleStar = async (starred: boolean) => {
    if (disabled) return
    setLocalBusy(starred ? 'star' : 'unstar')
    try {
      await onBatchStar(selectedIds, starred)
    } catch (err) {
      onNotify?.(err instanceof Error ? err.message : starred ? '批量收藏失败' : '批量取消收藏失败')
    } finally {
      setLocalBusy(null)
    }
  }

  const handleCreateTag = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!onCreateTag || creatingTag) return
    const clean = newTagName.trim()
    if (!clean) {
      newTagInputRef.current?.focus()
      return
    }
    setCreatingTag(true)
    setTagError('')
    try {
      const created = await onCreateTag(clean, newTagColor)
      setPickedTagIds((prev) => {
        const next = new Set(prev)
        next.add(created.id)
        return next
      })
      setNewTagName('')
      setTagSearch('')
      onNotify?.(`已新建并勾选标签「${created.name}」`)
    } catch (err) {
      setTagError(err instanceof Error ? err.message : '新建标签失败')
    } finally {
      setCreatingTag(false)
    }
  }

  const handleApplyTags = async () => {
    if (!canApplyTags) return
    if (tagMode === 'replace') {
      const action = pickedCount === 0
        ? `清空所选 ${selectedCount} 项的全部标签`
        : `将所选 ${selectedCount} 项的标签替换为勾选的 ${pickedCount} 个标签`
      if (!window.confirm(`确定${action}吗？\n未勾选的原有标签将被移除。原文件不受影响。`)) return
    }
    setLocalBusy('tags')
    setTagError('')
    try {
      await onBatchTags(selectedIds, Array.from(pickedTagIds), tagMode)
      setTagMode('add')
      setPickedTagIds(new Set())
      setTagSearch('')
      setTagOpen(false)
    } catch (err) {
      setTagError(err instanceof Error ? err.message : '批量打标失败')
    } finally {
      setLocalBusy(null)
    }
  }

  const currentModeMeta = MODE_OPTIONS.find((m) => m.value === tagMode) || MODE_OPTIONS[0]

  const getTagChipStyle = (checked: boolean) => {
    if (!checked) {
      return 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]'
    }
    if (tagMode === 'remove') {
      return 'border-[var(--crimson)] bg-[var(--crimson-soft)] text-[var(--crimson)] font-medium'
    }
    if (tagMode === 'replace') {
      return 'border-[var(--cobalt)] bg-[var(--cobalt-soft)] text-[var(--cobalt)] font-medium'
    }
    return 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)] font-medium'
  }

  return (
    <div className="fixed bottom-5 inset-x-0 z-40 flex justify-center px-4 pointer-events-none">
      <div
        role="toolbar"
        aria-label="批量操作栏"
        className="pointer-events-auto relative flex flex-wrap items-center justify-center gap-1.5 sm:gap-2 px-3 py-2 rounded-2xl border border-[var(--border-strong)] backdrop-blur-xl animate-modal max-w-full"
        style={{
          backgroundColor: 'color-mix(in srgb, var(--bg-elevated) 90%, transparent)',
          boxShadow: 'var(--shadow-modal)',
        }}
      >
        {tooMany && <p role="status" className="w-full text-center text-[12px] text-[var(--amber)]">
          可复制全部路径。收藏、打标和镜像导出每次最多 5,000 项，请缩小选择范围。
        </p>}
        {/* Left: Selection status & quick shortcuts */}
        {totalMatches > totalVisibleCount && <div className="w-full flex flex-wrap items-center justify-center gap-2 text-xs">
          <span>{selectedCount > selectedVisible ? `含未加载的 ${selectedCount-selectedVisible} 项` : `已加载 ${totalVisibleCount} / ${totalMatches} 项`}</span>
          {totalMatches <= 5000 ? <button type="button" className="text-[var(--accent)] underline cursor-pointer"
            onClick={onSelectMatches} disabled={isBusy || selectedCount === totalMatches}>全选全部 {totalMatches} 项</button>
            : <span>跨页全选上限 5,000 项，请先筛选</span>}
        </div>}
        <div className="flex items-center gap-1.5">
          <div
            aria-live="polite"
            className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-xl bg-[var(--accent-soft)] text-[var(--accent)] border border-[var(--accent)]/25 text-[12.5px] font-medium shrink-0"
          >
            <span className="w-1.5 h-1.5 rounded-full bg-[var(--accent)]" />
            <span>已选</span>
            <span className="font-mono-num font-semibold">{selectedCount}</span>
            <span>项</span>
          </div>

          <button
            type="button"
            onClick={onSelectAll}
            disabled={isAllSelected || totalVisibleCount === 0}
            aria-label={`全选当前页（共 ${totalVisibleCount} 项）`}
            title={`全选当前视图的 ${totalVisibleCount} 项`}
            className="inline-flex items-center gap-1 h-8 px-2 rounded-lg text-[12px] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-40 disabled:pointer-events-none transition-colors cursor-pointer shrink-0"
          >
            <CheckCheck className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">全选当前页</span>
          </button>

          <button
            type="button"
            onClick={onInvertSelection}
            disabled={totalVisibleCount === 0}
            aria-label="反选当前页"
            title="反转当前视图中的选中项"
            className="inline-flex items-center gap-1 h-8 px-2 rounded-lg text-[12px] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:opacity-40 disabled:pointer-events-none transition-colors cursor-pointer shrink-0"
          >
            <ArrowLeftRight className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">反选</span>
          </button>

          <button
            type="button"
            onClick={onClearSelection}
            aria-label="清空选择（Esc）"
            title="清空选择 (快捷键 Esc)"
            className="inline-flex items-center gap-1 h-8 px-2 rounded-lg text-[12px] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer shrink-0"
          >
            <X className="w-3.5 h-3.5" />
            <span className="hidden md:inline">清空</span>
            <kbd className="hidden lg:inline-block font-mono-num text-[10px] leading-none px-1 py-0.5 rounded bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-muted)]">
              Esc
            </kbd>
          </button>
        </div>

        {/* Hairline divider */}
        <span className="hidden sm:block w-px h-5 bg-[var(--border-subtle)] mx-0.5 shrink-0" />

        {/* Middle: Core batch operations */}
        <div className="flex flex-wrap items-center justify-center gap-1.5">
          <button type="button" className="shell-button text-[var(--forest)]" title="智能整理"
            onClick={() => onAnalyze(selectedIds)} disabled={isBusy}>
            <Sparkles size={15} />智能整理
          </button>
          {/* Batch Star */}
          <button type="button" className="shell-button" onClick={() => onNotes(selectedIds)} disabled={disabled}>
            <NotebookPen size={15} />批量备注
          </button>
          <button
            type="button"
            onClick={() => handleStar(true)}
            disabled={disabled}
            aria-label={`批量收藏所选 ${selectedCount} 项`}
            title={allSelectedStarred ? '所选项均已收藏' : '将所选项设为星标收藏'}
            className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--amber)] hover:bg-[var(--amber-soft)] hover:text-[var(--amber)] text-[12px] font-medium text-[var(--ink-primary)] disabled:opacity-50 transition-colors cursor-pointer shrink-0"
          >
            {activeBusy === 'star' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--amber)]" />
            ) : (
              <Star
                className={`w-3.5 h-3.5 ${
                  allSelectedStarred ? 'text-[var(--amber)] fill-current' : 'text-[var(--amber)]'
                }`}
              />
            )}
            <span>收藏</span>
          </button>

          {/* Batch Unstar */}
          <button
            type="button"
            onClick={() => handleStar(false)}
            disabled={disabled}
            aria-label={`取消收藏所选 ${selectedCount} 项`}
            title={someSelectedStarred || allSelectedStarred ? '移除所选项的星标收藏' : '取消收藏所选项'}
            className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] text-[12px] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] disabled:opacity-50 transition-colors cursor-pointer shrink-0"
          >
            {activeBusy === 'unstar' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <StarOff className="w-3.5 h-3.5 text-[var(--ink-muted)]" />
            )}
            <span>取消收藏</span>
          </button>

          {/* Batch Tagging Popover Trigger & Panel */}
          <div ref={popoverWrapperRef} className="shrink-0">
            <button
              type="button"
              onClick={() => {
                setTagOpen((v) => !v)
                setTagError('')
              }}
              disabled={disabled}
              aria-haspopup="dialog"
              aria-expanded={tagOpen}
              aria-label="打开批量打标面板"
              className={`inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border text-[12px] font-medium transition-colors cursor-pointer disabled:opacity-50 ${
                tagOpen
                  ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-primary)] hover:border-[var(--accent)] hover:bg-[var(--accent-soft)] hover:text-[var(--accent)]'
              }`}
            >
              {activeBusy === 'tags' ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[var(--accent)]" />
              ) : (
                <TagIcon className="w-3.5 h-3.5 text-[var(--accent)]" />
              )}
              <span>批量打标</span>
              <ChevronUp
                className={`w-3.5 h-3.5 opacity-75 transition-transform duration-150 ${
                  tagOpen ? 'rotate-180' : ''
                }`}
              />
            </button>

            {tagOpen && (
              <div
                role="dialog"
                aria-label="批量打标设置"
                className="absolute bottom-full mb-3 left-1/2 -translate-x-1/2 w-[348px] max-w-[calc(100vw-2rem)] max-h-[calc(100dvh-100%-3rem)] rounded-2xl border border-[var(--border-strong)] bg-[var(--bg-elevated)] overflow-y-auto overscroll-contain animate-modal"
                style={{ boxShadow: 'var(--shadow-popover)' }}
              >
                {/* Popover Header */}
                <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <TagIcon className="w-3.5 h-3.5 text-[var(--accent)] shrink-0" />
                    <span className="font-display text-[14.5px] font-semibold text-[var(--ink-primary)] truncate">
                      批量打标
                    </span>
                    <span className="text-[11px] font-mono-num px-1.5 py-0.5 rounded-md bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-muted)] shrink-0">
                      {selectedCount} 项
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setTagOpen(false)
                      setTagError('')
                    }}
                    aria-label="关闭批量打标面板"
                    className="p-1 rounded-lg hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>

                <div className="p-4 space-y-3.5">
                  {/* Mode Switcher */}
                  <div className="space-y-1.5">
                    <div
                      role="radiogroup"
                      aria-label="标签操作模式"
                      className="grid grid-cols-3 gap-1 p-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)]"
                    >
                      {MODE_OPTIONS.map((opt) => {
                        const active = tagMode === opt.value
                        return (
                          <button
                            key={opt.value}
                            type="button"
                            role="radio"
                            aria-checked={active}
                            onClick={() => {
                              setTagMode(opt.value)
                              setTagError('')
                            }}
                            className={`h-7 rounded-lg text-[12px] transition-all cursor-pointer ${
                              active
                                ? 'bg-[var(--bg-elevated)] text-[var(--ink-primary)] font-medium shadow-xs border border-[var(--border-subtle)]'
                                : 'text-[var(--ink-muted)] hover:text-[var(--ink-primary)]'
                            }`}
                          >
                            {opt.label}
                          </button>
                        )
                      })}
                    </div>
                    <p
                      className={`text-[11px] px-0.5 m-0 ${
                        tagMode === 'replace' && pickedCount === 0
                          ? 'text-[var(--amber)]'
                          : tagMode === 'remove'
                            ? 'text-[var(--crimson)]'
                            : 'text-[var(--ink-muted)]'
                      }`}
                    >
                      {tagMode === 'replace' && pickedCount === 0
                        ? '当前未勾选任何标签，应用后将清空所选项的全部标签'
                        : currentModeMeta.hint}
                    </p>
                  </div>

                  {/* Quick filter when tag list grows */}
                  {allTags.length > 8 && (
                    <div className="relative">
                      <Search className="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                      <input
                        type="text"
                        value={tagSearch}
                        onChange={(e) => setTagSearch(e.target.value)}
                        placeholder="筛选已有标签..."
                        aria-label="筛选已有标签"
                        className="w-full h-8 pl-8 pr-7 rounded-lg text-[12px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--accent)]"
                      />
                      {tagSearch && (
                        <button
                          type="button"
                          onClick={() => setTagSearch('')}
                          aria-label="清除筛选"
                          className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--ink-muted)] hover:text-[var(--ink-primary)] cursor-pointer"
                        >
                          <X className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  )}

                  {/* Existing tags grid */}
                  <div className="max-h-44 overflow-y-auto pr-0.5">
                    {filteredTags.length === 0 ? (
                      <div className="py-4 text-center text-[12px] text-[var(--ink-muted)] rounded-xl border border-dashed border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
                        {allTags.length === 0 ? '暂无标签，可在下方直接新建' : '未找到匹配标签'}
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {filteredTags.map((tag) => {
                          const checked = pickedTagIds.has(tag.id)
                          return (
                            <button
                              key={tag.id}
                              type="button"
                              aria-pressed={checked}
                              onClick={() => togglePickedTag(tag.id)}
                              className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[12px] transition-all cursor-pointer max-w-full ${getTagChipStyle(checked)}`}
                            >
                              <span
                                className="w-2 h-2 rounded-full shrink-0"
                                style={{ backgroundColor: tag.color }}
                              />
                              <span className="truncate">{tag.name}</span>
                              {typeof tag.count === 'number' && !checked && (
                                <span className="font-mono-num text-[10.5px] text-[var(--ink-muted)]">
                                  {tag.count}
                                </span>
                              )}
                              {checked && <Check className="w-3 h-3 shrink-0" />}
                            </button>
                          )
                        })}
                      </div>
                    )}
                  </div>

                  {/* Inline quick-create tag */}
                  {onCreateTag && (
                    <form
                      onSubmit={handleCreateTag}
                      className="pt-2.5 border-t border-[var(--border-subtle)] space-y-2"
                    >
                      <div className="flex items-center justify-between">
                        <span className="text-[11px] font-medium text-[var(--ink-muted)]">
                          快速新建标签（创建后自动勾选）
                        </span>
                        <div className="flex items-center gap-1">
                          {TAG_PALETTE.map((c) => (
                            <button
                              key={c}
                              type="button"
                              onClick={() => setNewTagColor(c)}
                              aria-label={`选择标签颜色 ${c}`}
                              aria-pressed={newTagColor === c}
                              className={`w-3 h-3 rounded-full cursor-pointer transition-transform ${
                                newTagColor === c
                                  ? 'scale-125 ring-2 ring-[var(--ink-primary)]/35'
                                  : 'opacity-80 hover:opacity-100'
                              }`}
                              style={{ backgroundColor: c }}
                            />
                          ))}
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <input
                          ref={newTagInputRef}
                          type="text"
                          value={newTagName}
                          onChange={(e) => setNewTagName(e.target.value)}
                          placeholder="输入新标签名称..."
                          aria-label="新标签名称"
                          className="flex-1 min-w-0 h-8 px-2.5 rounded-lg text-[12px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--accent)]"
                        />
                        <button
                          type="submit"
                          disabled={creatingTag || !newTagName.trim()}
                          aria-label="新建标签"
                          className="h-8 px-2.5 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] hover:border-[var(--accent)] text-[12px] text-[var(--ink-primary)] disabled:opacity-45 transition-colors cursor-pointer inline-flex items-center gap-1 shrink-0"
                        >
                          {creatingTag ? (
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          ) : (
                            <Plus className="w-3.5 h-3.5" />
                          )}
                          <span>新建</span>
                        </button>
                      </div>
                    </form>
                  )}

                  {tagError && (
                    <div
                      role="alert"
                      className="p-2 rounded-lg bg-[var(--crimson-soft)] text-[var(--crimson)] text-[11.5px]"
                    >
                      {tagError}
                    </div>
                  )}
                </div>

                {/* Popover Footer */}
                <div className="px-4 py-3 border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)]/70 flex items-center justify-between gap-2">
                  <span className="text-[11.5px] text-[var(--ink-muted)] font-mono-num">
                    {pickedCount > 200 ? '一次最多 200 个标签' : pickedCount > 0 ? `已选 ${pickedCount} 个标签` : '未勾选标签'}
                  </span>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => {
                        setTagOpen(false)
                        setTagError('')
                      }}
                      className="h-8 px-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] text-[12px] text-[var(--ink-secondary)] transition-colors cursor-pointer"
                    >
                      取消
                    </button>
                    <button
                      type="button"
                      onClick={handleApplyTags}
                      disabled={!canApplyTags}
                      className={`h-8 px-3.5 rounded-lg text-[12px] font-medium text-[var(--on-accent)] transition-colors cursor-pointer disabled:opacity-45 inline-flex items-center gap-1.5 ${
                        tagMode === 'remove'
                          ? 'bg-[var(--crimson)] hover:opacity-90'
                          : 'bg-[var(--accent)] hover:bg-[var(--accent-hover)]'
                      }`}
                    >
                      {activeBusy === 'tags' && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
                      <span>
                        {tagMode === 'replace' && pickedCount === 0
                          ? `清空 ${selectedCount} 项标签`
                          : `应用到 ${selectedCount} 项`}
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onCopyPaths}
            aria-label="复制所选文件路径"
            aria-keyshortcuts="Control+C Meta+C"
            title="按显示顺序复制完整路径（Ctrl+C）"
            className="inline-flex items-center gap-1.5 h-8 px-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] text-[12px] font-medium cursor-pointer"
          >
            <Copy className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">复制路径</span>
          </button>

          {/* Batch Mirror Export */}
          <button
            type="button"
            onClick={() => onExportMirror(selectedIds)}
            disabled={disabled}
            aria-label={`将所选 ${selectedCount} 项导出为无损镜像`}
            title="将当前选中项导出为 Windows 无损镜像文件夹"
            className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-[var(--forest)]/35 bg-[var(--forest-soft)] hover:border-[var(--forest)] text-[var(--forest)] text-[12px] font-medium disabled:opacity-50 transition-colors cursor-pointer shrink-0"
          >
            {activeBusy === 'export' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FolderOutput className="w-3.5 h-3.5" />
            )}
            <span className="hidden sm:inline">镜像导出</span>
          </button>
        </div>
      </div>
    </div>
  )
}
