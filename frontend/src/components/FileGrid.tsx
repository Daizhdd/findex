import { Eye, FolderOpen, Shield, Star } from 'lucide-react'
import type { EntryItem } from '../types'
import { CATEGORY_STYLE, formatBytes, formatRelativeTime, PROJECT_TYPE_LABELS } from '../utils'
import { CategoryIcon } from './CategoryIcon'

interface FileGridProps {
  entries: EntryItem[]
  selectedId: number | null
  onSelect: (entry: EntryItem) => void
  onQuickLook: (entry: EntryItem) => void
  onToggleStar: (entry: EntryItem) => void
  onReveal: (entry: EntryItem) => void
}

export function FileGrid({
  entries,
  selectedId,
  onSelect,
  onQuickLook,
  onToggleStar,
  onReveal,
}: FileGridProps) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-3.5">
      {entries.map((entry) => {
        const isSelected = selectedId === entry.id
        const style = CATEGORY_STYLE[entry.category] || CATEGORY_STYLE.other
        const isImg = entry.category === 'image' && !entry.is_project

        return (
          <div
            key={entry.id}
            onClick={() => onSelect(entry)}
            onDoubleClick={() => onQuickLook(entry)}
            className={`group relative rounded-xl border bg-[var(--bg-surface)] transition-all duration-150 cursor-pointer overflow-hidden flex flex-col ${
              isSelected
                ? 'border-[var(--accent)] ring-2 ring-[var(--accent-ring)]'
                : 'border-[var(--border-subtle)] hover:border-[var(--border-strong)] hover:-translate-y-0.5'
            }`}
            style={{ boxShadow: 'var(--shadow-card)' }}
          >
            {/* Visual Preview Header */}
            <div
              className="relative h-32 w-full flex items-center justify-center overflow-hidden border-b border-[var(--border-subtle)]"
              style={{ backgroundColor: entry.is_project ? 'var(--forest-soft)' : 'var(--bg-canvas)' }}
            >
              {isImg ? (
                <img
                  src={`/api/entries/${entry.id}/thumbnail`}
                  alt={entry.name}
                  loading="lazy"
                  className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300"
                />
              ) : entry.is_project ? (
                <div className="flex flex-col items-center gap-2 px-4 text-center">
                  <div className="w-11 h-11 rounded-xl bg-[var(--bg-surface)] border border-[var(--border-subtle)] flex items-center justify-center text-[var(--forest)] shadow-xs">
                    <CategoryIcon category="project" className="w-5 h-5" />
                  </div>
                  <div className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-[var(--bg-surface)] text-[var(--forest)] border border-[var(--border-subtle)]">
                    <Shield className="w-3 h-3" />
                    <span>
                      {PROJECT_TYPE_LABELS[entry.project_type] || '受保护工程'} ·{' '}
                      {entry.project_file_count} 项
                    </span>
                  </div>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-2">
                  <div
                    className="w-11 h-11 rounded-xl flex items-center justify-center"
                    style={{ backgroundColor: style.softVar, color: style.colorVar }}
                  >
                    <CategoryIcon category={entry.category} className="w-5 h-5" />
                  </div>
                  <span className="font-mono-num text-[11px] uppercase tracking-wider px-2 py-0.5 rounded bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[var(--ink-secondary)]">
                    {entry.ext ? entry.ext.replace('.', '') : 'FILE'}
                  </span>
                </div>
              )}

              {/* Hover Quick Actions */}
              <div className="absolute top-2 right-2 flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    onQuickLook(entry)
                  }}
                  title="空格秒预览 (Space)"
                  className="p-1.5 rounded-lg bg-[var(--bg-elevated)]/95 border border-[var(--border-subtle)] text-[var(--ink-secondary)] hover:text-[var(--accent)] shadow-xs cursor-pointer"
                >
                  <Eye className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    onReveal(entry)
                  }}
                  title="在资源管理器中定位原文件"
                  className="p-1.5 rounded-lg bg-[var(--bg-elevated)]/95 border border-[var(--border-subtle)] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] shadow-xs cursor-pointer"
                >
                  <FolderOpen className="w-3.5 h-3.5" />
                </button>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    onToggleStar(entry)
                  }}
                  title={entry.starred ? '取消星标' : '加星标'}
                  className={`p-1.5 rounded-lg bg-[var(--bg-elevated)]/95 border border-[var(--border-subtle)] shadow-xs cursor-pointer ${
                    entry.starred
                      ? 'text-[var(--amber)]'
                      : 'text-[var(--ink-secondary)] hover:text-[var(--amber)]'
                  }`}
                >
                  <Star className={`w-3.5 h-3.5 ${entry.starred ? 'fill-current' : ''}`} />
                </button>
              </div>

              {entry.starred && (
                <div className="absolute top-2 left-2 p-1 rounded-md bg-[var(--bg-elevated)]/90 text-[var(--amber)] group-hover:opacity-0 transition-opacity">
                  <Star className="w-3 h-3 fill-current" />
                </div>
              )}
            </div>

            {/* Body Metadata */}
            <div className="p-3 flex-1 flex flex-col justify-between gap-2">
              <div>
                <div
                  className="text-[13.5px] font-medium text-[var(--ink-primary)] truncate"
                  title={entry.name}
                >
                  {entry.name}
                </div>
                <div
                  className="text-[11px] text-[var(--ink-muted)] truncate mt-0.5"
                  title={entry.rel_path}
                >
                  {entry.mount_name} / {entry.rel_path}
                </div>
              </div>

              {entry.tags.length > 0 && (
                <div className="flex flex-wrap gap-1">
                  {entry.tags.slice(0, 3).map((t) => (
                    <span
                      key={t.id}
                      className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10.5px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-secondary)]"
                    >
                      <span
                        className="w-1.5 h-1.5 rounded-full"
                        style={{ backgroundColor: t.color }}
                      />
                      {t.name}
                    </span>
                  ))}
                  {entry.tags.length > 3 && (
                    <span className="text-[10.5px] text-[var(--ink-muted)] px-1">
                      +{entry.tags.length - 3}
                    </span>
                  )}
                </div>
              )}

              <div className="pt-1.5 border-t border-[var(--border-subtle)] flex items-center justify-between text-[11px] text-[var(--ink-muted)] font-mono-num">
                <span>{formatBytes(entry.size)}</span>
                <span>{formatRelativeTime(entry.mtime)}</span>
              </div>
            </div>
          </div>
        )
      })}
    </div>
  )
}
