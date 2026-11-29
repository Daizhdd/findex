import { useEffect, useState } from 'react'
import {
  ChevronLeft,
  ChevronRight,
  Code2,
  ExternalLink,
  Eye,
  File,
  Folder,
  FolderOpen,
  Music,
  Shield,
  Star,
  X,
} from 'lucide-react'
import { api } from '../api'
import type { EntryItem, EntryPreview } from '../types'
import {
  CATEGORY_STYLE,
  formatBytes,
  formatDateTime,
  PROJECT_TYPE_LABELS,
} from '../utils'
import { CategoryIcon } from './CategoryIcon'

interface QuickLookModalProps {
  entry: EntryItem
  index: number
  total: number
  onClose: () => void
  onPrev: () => void
  onNext: () => void
  onToggleStar: (entry: EntryItem) => void
  onOpen: (entry: EntryItem) => void
  onReveal: (entry: EntryItem) => void
}

export function QuickLookModal({
  entry,
  index,
  total,
  onClose,
  onPrev,
  onNext,
  onToggleStar,
  onOpen,
  onReveal,
}: QuickLookModalProps) {
  const [preview, setPreview] = useState<EntryPreview | null>(null)
  const [loading, setLoading] = useState(true)
  const isHtml = entry.ext.toLowerCase() === '.html' || entry.ext.toLowerCase() === '.htm'
  const [htmlMode, setHtmlMode] = useState<'render' | 'source'>('render')

  useEffect(() => {
    setHtmlMode('render')
    setLoading(true)
    setPreview(null)
    let cancelled = false
    api
      .getEntryPreview(entry.id)
      .then((res) => {
        if (!cancelled) setPreview(res)
      })
      .catch(() => {
        if (!cancelled) setPreview({ kind: 'none', reason: '预览加载失败' })
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [entry.id])

  const style = CATEGORY_STYLE[entry.category] || CATEGORY_STYLE.other
  const rawUrl = `/api/entries/${entry.id}/raw`

  return (
    <div
      onClick={onClose}
      className="fixed inset-0 z-50 bg-black/50 backdrop-blur-[3px] flex items-center justify-center p-4 sm:p-6"
    >
      <div
        onClick={(e) => e.stopPropagation()}
        className="relative w-full max-w-5xl h-[84vh] rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-col overflow-hidden animate-modal"
        style={{ boxShadow: 'var(--shadow-modal)' }}
      >
        {/* Top Bar */}
        <div className="px-5 py-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2.5 min-w-0">
            <span
              className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
              style={{ backgroundColor: style.softVar, color: style.colorVar }}
            >
              <CategoryIcon category={entry.category} className="w-4 h-4" />
            </span>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2 className="text-[15px] font-semibold text-[var(--ink-primary)] truncate">
                  {entry.name}
                </h2>
                <span className="font-mono-num text-[11px] px-1.5 py-0.5 rounded bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-muted)] shrink-0">
                  {index + 1} / {total}
                </span>
              </div>
              <div className="text-[11.5px] text-[var(--ink-muted)] font-mono-num truncate">
                {formatBytes(entry.size)} · {formatDateTime(entry.mtime)} · {entry.mount_name} /{' '}
                {entry.rel_path}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {isHtml && !entry.is_project && (
              <div className="flex items-center p-0.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] mr-1">
                <button
                  type="button"
                  onClick={() => setHtmlMode('render')}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[12px] transition-colors cursor-pointer ${
                    htmlMode === 'render'
                      ? 'bg-[var(--bg-elevated)] text-[var(--accent)] font-medium shadow-xs'
                      : 'text-[var(--ink-muted)] hover:text-[var(--ink-primary)]'
                  }`}
                >
                  <Eye className="w-3.5 h-3.5" />
                  <span>渲染效果</span>
                </button>
                <button
                  type="button"
                  onClick={() => setHtmlMode('source')}
                  className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[12px] transition-colors cursor-pointer ${
                    htmlMode === 'source'
                      ? 'bg-[var(--bg-elevated)] text-[var(--accent)] font-medium shadow-xs'
                      : 'text-[var(--ink-muted)] hover:text-[var(--ink-primary)]'
                  }`}
                >
                  <Code2 className="w-3.5 h-3.5" />
                  <span>源码</span>
                </button>
              </div>
            )}

            <button
              type="button"
              onClick={() => onToggleStar(entry)}
              title={entry.starred ? '取消星标' : '加星标'}
              className={`p-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] transition-colors cursor-pointer ${
                entry.starred ? 'text-[var(--amber)]' : 'text-[var(--ink-muted)]'
              }`}
            >
              <Star className={`w-4 h-4 ${entry.starred ? 'fill-current' : ''}`} />
            </button>

            <button
              type="button"
              onClick={() => onReveal(entry)}
              title="在资源管理器中定位原文件"
              className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] text-[12px] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] cursor-pointer"
            >
              <FolderOpen className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">定位</span>
            </button>

            <button
              type="button"
              onClick={() => onOpen(entry)}
              className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[12px] font-medium cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span>打开</span>
            </button>

            <button
              type="button"
              onClick={onClose}
              title="关闭预览 (Space / Esc)"
              className="p-1.5 rounded-lg hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] cursor-pointer ml-0.5"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Main Preview Canvas */}
        <div className="relative flex-1 min-h-0 bg-[var(--bg-canvas)] flex items-center justify-center overflow-hidden">
          {/* Left / Right Floating Navigation */}
          {total > 1 && (
            <>
              <button
                type="button"
                onClick={onPrev}
                title="上一项 (←)"
                className="absolute left-3 top-1/2 -translate-y-1/2 z-10 w-10 h-10 rounded-full bg-[var(--bg-elevated)]/90 border border-[var(--border-subtle)] hover:border-[var(--accent)] text-[var(--ink-primary)] flex items-center justify-center shadow-md transition-all cursor-pointer opacity-80 hover:opacity-100"
              >
                <ChevronLeft className="w-5 h-5" />
              </button>
              <button
                type="button"
                onClick={onNext}
                title="下一项 (→)"
                className="absolute right-3 top-1/2 -translate-y-1/2 z-10 w-10 h-10 rounded-full bg-[var(--bg-elevated)]/90 border border-[var(--border-subtle)] hover:border-[var(--accent)] text-[var(--ink-primary)] flex items-center justify-center shadow-md transition-all cursor-pointer opacity-80 hover:opacity-100"
              >
                <ChevronRight className="w-5 h-5" />
              </button>
            </>
          )}

          {loading ? (
            <div className="text-[13px] text-[var(--ink-muted)]">正在加载预览...</div>
          ) : isHtml && !entry.is_project && htmlMode === 'render' ? (
            <iframe
              key={entry.id}
              src={rawUrl}
              title={entry.name}
              sandbox="allow-scripts allow-same-origin"
              className="w-full h-full border-0 bg-white"
            />
          ) : preview?.kind === 'image' && preview.url ? (
            <div className="w-full h-full p-6 flex items-center justify-center overflow-auto">
              <img
                src={preview.url}
                alt={entry.name}
                className="max-w-full max-h-full rounded-lg object-contain shadow-sm"
              />
            </div>
          ) : preview?.kind === 'video' && preview.url ? (
            <div className="w-full h-full p-4 flex items-center justify-center bg-black/90">
              <video
                key={entry.id}
                controls
                autoPlay
                src={preview.url}
                className="max-w-full max-h-full rounded-lg"
              />
            </div>
          ) : preview?.kind === 'audio' && preview.url ? (
            <div className="w-full max-w-md mx-auto p-8 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-center space-y-5 shadow-sm">
              <div className="w-16 h-16 mx-auto rounded-2xl bg-[var(--amber-soft)] text-[var(--amber)] flex items-center justify-center">
                <Music className="w-8 h-8" />
              </div>
              <div>
                <div className="text-[15px] font-semibold text-[var(--ink-primary)] break-all">
                  {entry.name}
                </div>
                <div className="text-[12px] text-[var(--ink-muted)] font-mono-num mt-1">
                  {formatBytes(entry.size)}
                </div>
              </div>
              <audio key={entry.id} controls autoPlay src={preview.url} className="w-full" />
            </div>
          ) : preview?.kind === 'pdf' && preview.url ? (
            <iframe
              key={entry.id}
              src={preview.url}
              title={entry.name}
              className="w-full h-full border-0 bg-white"
            />
          ) : preview?.kind === 'text' ? (
            <div className="w-full h-full overflow-auto px-14 py-5">
              <pre className="text-[12.5px] leading-relaxed font-mono-num text-[var(--ink-primary)] whitespace-pre-wrap break-all m-0">
                {preview.content}
              </pre>
              {preview.truncated && (
                <div className="mt-4 pt-3 border-t border-[var(--border-subtle)] text-[12px] text-[var(--ink-muted)]">
                  仅展示前 64 KB 内容，点击右上角「打开」用本地编辑器查看完整文件
                </div>
              )}
            </div>
          ) : preview?.kind === 'project' ? (
            <div className="w-full max-w-2xl mx-auto p-6 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] space-y-4 max-h-[70vh] flex flex-col">
              <div className="flex items-center justify-between gap-3">
                <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[var(--forest-soft)] text-[var(--forest)] text-[12.5px] font-medium">
                  <Shield className="w-4 h-4" />
                  <span>
                    受保护工程单元 · {PROJECT_TYPE_LABELS[entry.project_type] || entry.project_type}
                  </span>
                </div>
                <span className="text-[12px] font-mono-num text-[var(--ink-muted)]">
                  共 {entry.project_file_count} 个内部文件 · {formatBytes(entry.size)}
                </span>
              </div>
              <div className="flex-1 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5 pr-1">
                {(preview.children || []).map((c) => (
                  <div
                    key={c.name}
                    className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-[var(--bg-canvas)] text-[12.5px] text-[var(--ink-primary)]"
                  >
                    {c.is_dir ? (
                      <Folder className="w-4 h-4 text-[var(--amber)] shrink-0" />
                    ) : (
                      <File className="w-4 h-4 text-[var(--ink-muted)] shrink-0" />
                    )}
                    <span className="truncate font-mono-num">{c.name}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="max-w-md mx-auto p-8 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-center space-y-4">
              <div
                className="w-16 h-16 mx-auto rounded-2xl flex items-center justify-center"
                style={{ backgroundColor: style.softVar, color: style.colorVar }}
              >
                <CategoryIcon category={entry.category} className="w-8 h-8" />
              </div>
              <div className="space-y-1">
                <div className="text-[15px] font-semibold text-[var(--ink-primary)] break-all">
                  {entry.name}
                </div>
                <div className="text-[12.5px] text-[var(--ink-muted)]">
                  {preview?.reason || '该专业格式暂不支持内嵌预览'}
                </div>
              </div>
              <button
                type="button"
                onClick={() => onOpen(entry)}
                className="inline-flex items-center gap-1.5 h-9 px-4 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[13px] font-medium cursor-pointer"
              >
                <ExternalLink className="w-4 h-4" />
                <span>使用系统默认程序打开</span>
              </button>
            </div>
          )}
        </div>

        {/* Footer Hints */}
        <div className="px-5 py-2 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] flex items-center justify-between text-[11.5px] text-[var(--ink-muted)] shrink-0">
          <div className="flex items-center gap-3 flex-wrap">
            <span>
              <kbd className="px-1.5 py-0.5 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] font-mono-num text-[10.5px] text-[var(--ink-primary)]">
                Space
              </kbd>{' '}
              关闭预览
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] font-mono-num text-[10.5px] text-[var(--ink-primary)]">
                ←
              </kbd>{' '}
              <kbd className="px-1.5 py-0.5 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] font-mono-num text-[10.5px] text-[var(--ink-primary)]">
                →
              </kbd>{' '}
              连翻上下项
            </span>
            <span>
              <kbd className="px-1.5 py-0.5 rounded border border-[var(--border-strong)] bg-[var(--bg-canvas)] font-mono-num text-[10.5px] text-[var(--ink-primary)]">
                Esc
              </kbd>{' '}
              退出
            </span>
          </div>
          {entry.tags.length > 0 && (
            <div className="hidden md:flex items-center gap-1.5">
              {entry.tags.slice(0, 4).map((t) => (
                <span
                  key={t.id}
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[11px] text-[var(--ink-secondary)]"
                >
                  <span className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: t.color }} />
                  {t.name}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
