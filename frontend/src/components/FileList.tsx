import { ExternalLink, FolderOpen, Shield, Star } from 'lucide-react'
import type { EntryItem } from '../types'
import { CATEGORY_STYLE, formatBytes, formatRelativeTime, PROJECT_TYPE_LABELS } from '../utils'
import { CategoryIcon } from './CategoryIcon'

interface FileListProps {
  entries: EntryItem[]
  selectedId: number | null
  onSelect: (entry: EntryItem) => void
  onQuickLook: (entry: EntryItem) => void
  onToggleStar: (entry: EntryItem) => void
  onOpen: (entry: EntryItem) => void
  onReveal: (entry: EntryItem) => void
}

export function FileList({
  entries,
  selectedId,
  onSelect,
  onQuickLook,
  onToggleStar,
  onOpen,
  onReveal,
}: FileListProps) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[11.5px] font-medium text-[var(--ink-muted)]">
              <th className="py-2.5 pl-4 pr-2 w-8"></th>
              <th className="py-2.5 px-2">名称与相对路径</th>
              <th className="py-2.5 px-3 w-28">分类</th>
              <th className="py-2.5 px-3 w-48">标签</th>
              <th className="py-2.5 px-3 w-24 text-right">体积</th>
              <th className="py-2.5 px-3 w-28 text-right">修改时间</th>
              <th className="py-2.5 pl-2 pr-4 w-24 text-right">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border-subtle)] text-[13px]">
            {entries.map((entry) => {
              const isSelected = selectedId === entry.id
              const style = CATEGORY_STYLE[entry.category] || CATEGORY_STYLE.other
              return (
                <tr
                  key={entry.id}
                  onClick={() => onSelect(entry)}
                  onDoubleClick={() => onQuickLook(entry)}
                  className={`group transition-colors cursor-pointer ${
                    isSelected
                      ? 'bg-[var(--bg-active)]'
                      : 'hover:bg-[var(--bg-hover)]/60'
                  }`}
                >
                  <td className="py-2.5 pl-4 pr-2">
                    <button
                      onClick={(e) => {
                        e.stopPropagation()
                        onToggleStar(entry)
                      }}
                      className={`cursor-pointer ${
                        entry.starred
                          ? 'text-[var(--amber)]'
                          : 'text-[var(--border-strong)] group-hover:text-[var(--ink-muted)] hover:text-[var(--amber)]'
                      }`}
                    >
                      <Star className={`w-3.5 h-3.5 ${entry.starred ? 'fill-current' : ''}`} />
                    </button>
                  </td>
                  <td className="py-2.5 px-2 max-w-[360px]">
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div
                        className="w-7 h-7 rounded-md flex items-center justify-center shrink-0"
                        style={{ backgroundColor: style.softVar, color: style.colorVar }}
                      >
                        <CategoryIcon category={entry.category} className="w-3.5 h-3.5" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="font-medium text-[var(--ink-primary)] truncate">
                            {entry.name}
                          </span>
                          {entry.is_project && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.2 rounded text-[10px] bg-[var(--forest-soft)] text-[var(--forest)] shrink-0">
                              <Shield className="w-2.5 h-2.5" />
                              {PROJECT_TYPE_LABELS[entry.project_type] || '工程'} ·{' '}
                              {entry.project_file_count}
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[var(--ink-muted)] truncate">
                          {entry.mount_name} / {entry.rel_path}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="py-2.5 px-3">
                    <span
                      className="inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-medium"
                      style={{ backgroundColor: style.softVar, color: style.colorVar }}
                    >
                      {style.label}
                    </span>
                  </td>
                  <td className="py-2.5 px-3">
                    <div className="flex flex-wrap gap-1">
                      {entry.tags.slice(0, 2).map((t) => (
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
                      {entry.tags.length > 2 && (
                        <span className="text-[11px] text-[var(--ink-muted)]">
                          +{entry.tags.length - 2}
                        </span>
                      )}
                    </div>
                  </td>
                  <td className="py-2.5 px-3 text-right font-mono-num text-[12px] text-[var(--ink-secondary)]">
                    {formatBytes(entry.size)}
                  </td>
                  <td className="py-2.5 px-3 text-right font-mono-num text-[12px] text-[var(--ink-muted)]">
                    {formatRelativeTime(entry.mtime)}
                  </td>
                  <td className="py-2.5 pl-2 pr-4 text-right">
                    <div className="inline-flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          onOpen(entry)
                        }}
                        title="默认程序打开"
                        className="p-1.5 rounded hover:bg-[var(--bg-canvas)] text-[var(--ink-secondary)] hover:text-[var(--accent)] cursor-pointer"
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={(e) => {
                          e.stopPropagation()
                          onReveal(entry)
                        }}
                        title="在资源管理器中定位"
                        className="p-1.5 rounded hover:bg-[var(--bg-canvas)] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] cursor-pointer"
                      >
                        <FolderOpen className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}
