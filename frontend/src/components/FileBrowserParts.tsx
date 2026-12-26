/// <reference types="vite/client" />
import { useState, type CSSProperties, type KeyboardEvent, type MouseEvent } from 'react'
import { Check, ExternalLink, Eye, FolderOpen, Minus, ShieldCheck, Star } from 'lucide-react'
import type { EntryItem } from '../types'
import { CATEGORY_STYLE, formatBytes, formatDateTime, formatRelativeTime, PROJECT_TYPE_LABELS } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import styles from './FileBrowser.module.css'

export interface FileBrowserProps {
  entries: EntryItem[]
  selectedId: number | null
  onSelect: (entry: EntryItem) => void
  onQuickLook: (entry: EntryItem) => void
  onToggleStar: (entry: EntryItem) => void
  onReveal: (entry: EntryItem) => void
  multiSelectedIds?: Set<number>
  isMultiSelectMode?: boolean
  onToggleMultiSelect?: (id: number) => void
  onItemClick?: (entry: EntryItem, e: MouseEvent) => void
}

// One Tab stop per browser, then the focused item's actions. Arrow keys
// move focus without forcing the details pane open; Enter selects a file.
export function useFileNavigation({ entries, selectedId, onSelect, onQuickLook, onItemClick }: FileBrowserProps) {
  const [focusId, setFocusId] = useState<number | null>(null)
  const currentId = entries.some((item) => item.id === focusId)
    ? focusId
    : selectedId ?? entries[0]?.id

  function navigate(event: KeyboardEvent<HTMLButtonElement>, entry: EntryItem, index: number) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || event.defaultPrevented) return
    if (event.key === ' ' || event.code === 'Space') {
      event.preventDefault()
      if (!event.repeat) onQuickLook(entry)
      return
    }
    const view = event.currentTarget.closest<HTMLElement>('[data-file-view]')
    if (!view) return
    const last = entries.length - 1
    let next = index
    switch (event.key) {
      case 'Home': next = 0; break
      case 'End': next = last; break
      case 'ArrowLeft': next = index - 1; break
      case 'ArrowRight': next = index + 1; break
      case 'ArrowUp':
      case 'ArrowDown': {
        // Use the actual container, not the viewport: opening the drawer
        // can change the column count without firing a resize event.
        const columns = view.dataset.fileView === 'grid'
          ? getComputedStyle(view).gridTemplateColumns.trim().split(/\s+/).length
          : 1
        if (event.key === 'ArrowUp') next = index >= columns ? index - columns : index
        else if (Math.floor(index / columns) < Math.floor(last / columns)) {
          next = Math.min(last, index + columns)
        }
        break
      }
      default: return
    }
    event.preventDefault()
    if (next < 0 || next > last || next === index) return
    const target = entries[next]
    view.querySelector<HTMLButtonElement>(`[data-file-primary="${target.id}"]`)?.focus()
    if (selectedId !== null) onSelect(target)
  }

  function primary(entry: EntryItem, index: number) {
    return {
      type: 'button' as const,
      'data-file-primary': entry.id,
      'aria-current': selectedId === entry.id ? true : undefined,
      'aria-keyshortcuts': 'Enter Space ArrowLeft ArrowRight ArrowUp ArrowDown Home End',
      tabIndex: entry.id === currentId ? 0 : -1,
      title: onItemClick
        ? `${entry.path}\n单击查看详情 · Ctrl/Shift 多选 · 双击或按空格预览`
        : `${entry.path}\n单击查看详情 · 双击或按空格预览`,
      onFocus: () => setFocusId(entry.id),
      onClick: (event: MouseEvent<HTMLButtonElement>) => {
        if (onItemClick) onItemClick(entry, event)
        else onSelect(entry)
      },
      onDoubleClick: () => onQuickLook(entry),
      onKeyDown: (event: KeyboardEvent<HTMLButtonElement>) => navigate(event, entry, index),
    }
  }

  return { primary, currentId }
}

export function MultiSelectCheckbox({
  checked,
  indeterminate = false,
  active = true,
  disabled = false,
  label,
  title,
  className,
  onToggle,
}: {
  checked: boolean
  indeterminate?: boolean
  active?: boolean
  disabled?: boolean
  label: string
  title?: string
  className?: string
  onToggle: () => void
}) {
  const ariaChecked = checked ? true : indeterminate ? 'mixed' : false
  return (
    <button
      type="button"
      role="checkbox"
      aria-checked={ariaChecked}
      aria-label={label}
      title={title ?? label}
      tabIndex={active ? 0 : -1}
      disabled={disabled}
      data-checked={checked ? 'true' : undefined}
      data-indeterminate={indeterminate && !checked ? 'true' : undefined}
      className={className}
      onClick={(event) => {
        event.stopPropagation()
        onToggle()
      }}
      onDoubleClick={(event) => event.stopPropagation()}
    >
      <span className={styles.checkBox} aria-hidden="true">
        {checked ? (
          <Check size={12} strokeWidth={2.7} />
        ) : indeterminate ? (
          <Minus size={12} strokeWidth={2.7} />
        ) : null}
      </span>
    </button>
  )
}

export function FileActions({
  entry, active, onQuickLook, onToggleStar, onReveal, onOpen,
}: Pick<FileBrowserProps, 'onQuickLook' | 'onToggleStar' | 'onReveal'> & {
  entry: EntryItem
  active: boolean
  onOpen?: (entry: EntryItem) => void
}) {
  const actions = [
    { Icon: Eye, name: '预览', shortcut: '空格', action: onQuickLook },
    { Icon: FolderOpen, name: '定位原文件', action: onReveal },
    ...(onOpen ? [{ Icon: ExternalLink, name: '用默认程序打开', action: onOpen }] : []),
    { Icon: Star, name: entry.starred ? '取消星标' : '添加星标', action: onToggleStar },
  ]
  return (
    <div className={styles.actions}>
      {actions.map(({ Icon, name, shortcut, action }) => (
        <button
          key={Icon.displayName}
          type="button"
          tabIndex={active ? 0 : -1}
          title={shortcut ? `${name}（${shortcut}）` : name}
          aria-label={`${name}：${entry.name}`}
          aria-pressed={Icon === Star ? entry.starred : undefined}
          onClick={() => action(entry)}
        >
          <Icon aria-hidden="true" size={16} strokeWidth={1.7} fill={Icon === Star && entry.starred ? 'currentColor' : 'none'} />
        </button>
      ))}
    </div>
  )
}

export function FileArtwork({ entry, small = false }: { entry: EntryItem; small?: boolean }) {
  const { softVar, colorVar } = CATEGORY_STYLE[entry.category] ?? CATEGORY_STYLE.other
  const tone = { '--file-tone': colorVar, '--file-tint': softVar } as CSSProperties
  const [failed, setFailed] = useState('')
  const thumbnail = `/api/entries/${entry.id}/thumbnail?v=${entry.mtime}`
  const extension = entry.ext.replace(/^\./, '').toUpperCase()

  if (entry.category === 'image' && !entry.is_project && failed !== thumbnail) {
    return (
      <img
        className={styles.photo}
        src={thumbnail}
        alt=""
        loading="lazy"
        decoding="async"
        draggable={false}
        onError={() => setFailed(thumbnail)}
      />
    )
  }

  if (entry.is_project) {
    return (
      <span className={styles.folder} style={tone} aria-hidden="true">
        <svg viewBox="0 0 78 62" fill="none">
          <path d="M5 53V9a5 5 0 0 1 5-5h19l7 7h31a5 5 0 0 1 5 5v37Z" fill="currentColor" opacity=".72" />
          <rect x="10" y="15" width="57" height="35" rx="3" fill="var(--bg-elevated)" />
          <path d="M6 19h66c2 0 4 2 4 4l-4 30a5 5 0 0 1-5 5H11a5 5 0 0 1-5-5L2 23c0-2 2-4 4-4Z" fill="currentColor" />
        </svg>
        <ShieldCheck strokeWidth={1.7} />
      </span>
    )
  }

  return (
    <span className={styles.sheet} style={tone} aria-hidden="true">
      <svg viewBox="0 0 54 66" fill="none">
        <path d="M7 1h26l20 20v38a6 6 0 0 1-6 6H7a6 6 0 0 1-6-6V7a6 6 0 0 1 6-6Z"
          fill="var(--bg-elevated)" stroke="var(--border-strong)" />
        <path d="M33 1v14a6 6 0 0 0 6 6h14" fill="var(--file-tint)" stroke="var(--border-strong)" />
      </svg>
      <CategoryIcon category={entry.category} className={styles.symbol} />
      {!small && extension && <span>{extension}</span>}
    </span>
  )
}

// Keep the extension readable even when a very long stem is elided.
export function HitExcerpt({ entry }: { entry: EntryItem }) {
  const hit = entry.search_hit
  if (!hit) return null
  return <span className={styles.excerpt} title={hit.before + hit.match + hit.after}>
    <strong>{hit.scope}</strong> {hit.before}<mark>{hit.match}</mark>{hit.after}
  </span>
}

export function FileName({ entry }: { entry: EntryItem }) {
  const ext = entry.ext && entry.name.toLowerCase().endsWith(entry.ext.toLowerCase())
    && entry.name.length > entry.ext.length ? entry.name.slice(-entry.ext.length) : ''
  const relative = entry.rel_path.replaceAll('\\', '/')
  const parent = relative.slice(0, Math.max(0, relative.lastIndexOf('/')))
  return (
    <span className={styles.identity}>
      <span className={styles.name} title={entry.name} dir="auto">
        <span>{ext ? entry.name.slice(0, -ext.length) : entry.name}</span>
        {ext && <span>{ext}</span>}
      </span>
      <span className={styles.path} title={entry.path}>
        {entry.mount_name}{parent && ` / ${parent}`}
      </span>
      <HitExcerpt entry={entry} />
    </span>
  )
}

export function ProjectInfo({ entry }: { entry: EntryItem }) {
  if (!entry.is_project) return null
  const project = PROJECT_TYPE_LABELS[entry.project_type] ?? '工程'
  return (
    <span className={styles.project} title={`受保护的${project} · ${entry.project_file_count} 项`}>
      {project} · {entry.project_file_count} 项
    </span>
  )
}

export function FileTags({ entry }: { entry: EntryItem }) {
  if (!entry.tags.length) return null
  const label = entry.tags.map((tag) => tag.name).join('、')
  return (
    <span className={styles.tags} title={label}>
      <span className="sr-only">标签：{label}</span>
      {entry.tags.slice(0, 2).map((tag) => (
        <span key={tag.id} className={styles.tag} aria-hidden="true">
          <i style={{ backgroundColor: tag.color }} />
          <span>{tag.name}</span>
        </span>
      ))}
      {entry.tags.length > 2 && <span aria-hidden="true">+{entry.tags.length - 2}</span>}
    </span>
  )
}

export function FileStats({ entry }: { entry: EntryItem }) {
  return (
    <span className={styles.stats}>
      <span>{formatBytes(entry.size)}</span>
      <span aria-hidden="true">·</span>
      <span title={formatDateTime(entry.mtime)}>{formatRelativeTime(entry.mtime)}</span>
    </span>
  )
}
