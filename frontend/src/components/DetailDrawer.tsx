import { useEffect, useState } from 'react'
import {
  Check,
  Copy,
  ExternalLink,
  Eye,
  File,
  Folder,
  FolderOpen,
  Plus,
  Shield,
  Star,
  Tag as TagIcon,
  X,
} from 'lucide-react'
import { api } from '../api'
import type { EntryItem, EntryPreview, TagItem } from '../types'
import {
  CATEGORY_STYLE,
  formatBytes,
  formatDateTime,
  PROJECT_TYPE_LABELS,
} from '../utils'
import { CategoryIcon } from './CategoryIcon'

interface DetailDrawerProps {
  entry: EntryItem
  allTags: TagItem[]
  onClose: () => void
  onEntryUpdated: (updated: EntryItem) => void
  onTagsChanged: () => void
  onOpen: (entry: EntryItem) => void
  onReveal: (entry: EntryItem) => void
  onQuickLook: (entry: EntryItem) => void
  onNotify: (msg: string) => void
}

const TAG_PALETTE = ['#C5522D', '#2D7554', '#2B6294', '#B27816', '#784B88', '#5A564D']

export function DetailDrawer({
  entry,
  allTags,
  onClose,
  onEntryUpdated,
  onTagsChanged,
  onOpen,
  onReveal,
  onQuickLook,
  onNotify,
}: DetailDrawerProps) {
  const [preview, setPreview] = useState<EntryPreview | null>(null)
  const [loadingPreview, setLoadingPreview] = useState(false)
  const [note, setNote] = useState(entry.note || '')
  const [savingNote, setSavingNote] = useState(false)
  const [copied, setCopied] = useState(false)
  const [newTagName, setNewTagName] = useState('')
  const [newTagColor, setNewTagColor] = useState(TAG_PALETTE[0])

  useEffect(() => {
    setNote(entry.note || '')
    setLoadingPreview(true)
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
        if (!cancelled) setLoadingPreview(false)
      })
    return () => {
      cancelled = true
    }
  }, [entry.id])

  const style = CATEGORY_STYLE[entry.category] || CATEGORY_STYLE.other
  const assignedTagIds = new Set(entry.tags.map((t) => t.id))

  const handleCopyPath = async () => {
    try {
      await navigator.clipboard.writeText(entry.path)
      setCopied(true)
      onNotify('已复制原文件完整路径')
      setTimeout(() => setCopied(false), 1600)
    } catch {
      onNotify('复制失败，请手动复制')
    }
  }

  const handleToggleStar = async () => {
    const updated = await api.updateEntry(entry.id, { starred: !entry.starred })
    onEntryUpdated(updated)
  }

  const handleSaveNote = async () => {
    if (note === (entry.note || '')) return
    setSavingNote(true)
    try {
      const updated = await api.updateEntry(entry.id, { note })
      onEntryUpdated(updated)
      onNotify('备注已保存（仅写入本地索引，不改动原文件）')
    } finally {
      setSavingNote(false)
    }
  }

  const handleToggleTag = async (tagId: number) => {
    const next = new Set(assignedTagIds)
    if (next.has(tagId)) next.delete(tagId)
    else next.add(tagId)
    const updated = await api.setEntryTags(entry.id, Array.from(next))
    onEntryUpdated(updated)
    onTagsChanged()
  }

  const handleCreateAndBindTag = async (e: React.FormEvent) => {
    e.preventDefault()
    const clean = newTagName.trim()
    if (!clean) return
    const tag = await api.createTag(clean, newTagColor)
    const next = Array.from(new Set([...Array.from(assignedTagIds), tag.id]))
    const updated = await api.setEntryTags(entry.id, next)
    setNewTagName('')
    onEntryUpdated(updated)
    onTagsChanged()
    onNotify(`已添加标签「${tag.name}」`)
  }

  return (
    <aside
      className="w-[390px] xl:w-[420px] shrink-0 h-full border-l border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-col animate-drawer z-20"
      style={{ boxShadow: 'var(--shadow-drawer)' }}
    >
      {/* Header */}
      <div className="px-5 py-3.5 border-b border-[var(--border-subtle)] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span
            className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0"
            style={{ backgroundColor: style.softVar, color: style.colorVar }}
          >
            <CategoryIcon category={entry.category} className="w-4 h-4" />
          </span>
          <span className="text-[13px] font-medium text-[var(--ink-secondary)] truncate">
            {style.label}
          </span>
        </div>
        <div className="flex items-center gap-1">
          <button
            onClick={() => onQuickLook(entry)}
            title="大屏秒预览 (快捷键 Space)"
            className="inline-flex items-center gap-1 px-2 py-1 rounded-lg hover:bg-[var(--bg-hover)] text-[11.5px] text-[var(--ink-secondary)] hover:text-[var(--accent)] transition-colors cursor-pointer"
          >
            <Eye className="w-3.5 h-3.5" />
            <span>大屏预览</span>
          </button>
          <button
            onClick={handleToggleStar}
            title={entry.starred ? '取消星标' : '收藏星标'}
            className={`p-1.5 rounded-lg hover:bg-[var(--bg-hover)] transition-colors cursor-pointer ${
              entry.starred ? 'text-[var(--amber)]' : 'text-[var(--ink-muted)]'
            }`}
          >
            <Star className={`w-4 h-4 ${entry.starred ? 'fill-current' : ''}`} />
          </button>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      {/* Scrollable Body */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-5">
        {/* Title & Primary Actions */}
        <div>
          <h2 className="text-[16px] font-semibold text-[var(--ink-primary)] break-all leading-snug">
            {entry.name}
          </h2>
          {entry.is_project && (
            <div className="mt-2 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[11.5px] bg-[var(--forest-soft)] text-[var(--forest)] font-medium">
              <Shield className="w-3.5 h-3.5" />
              <span>
                受保护工程单元（{PROJECT_TYPE_LABELS[entry.project_type] || entry.project_type}）·
                内部含 {entry.project_file_count} 个文件，已自动折叠防拆分
              </span>
            </div>
          )}

          <div className="mt-3.5 grid grid-cols-2 gap-2">
            <button
              onClick={() => onOpen(entry)}
              className="flex items-center justify-center gap-1.5 h-9 px-3 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[12.5px] font-medium transition-colors cursor-pointer"
            >
              <ExternalLink className="w-3.5 h-3.5" />
              <span>默认程序打开</span>
            </button>
            <button
              onClick={() => onReveal(entry)}
              className="flex items-center justify-center gap-1.5 h-9 px-3 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] text-[var(--ink-primary)] text-[12.5px] font-medium transition-colors cursor-pointer"
            >
              <FolderOpen className="w-3.5 h-3.5" />
              <span>资源管理器定位</span>
            </button>
          </div>
        </div>

        {/* Live Lightweight Preview */}
        <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] overflow-hidden">
          {loadingPreview ? (
            <div className="h-44 flex items-center justify-center text-[12px] text-[var(--ink-muted)]">
              正在加载轻预览...
            </div>
          ) : preview?.kind === 'image' && preview.url ? (
            <div className="p-2 flex items-center justify-center bg-[var(--bg-canvas)]">
              <img
                src={preview.url}
                alt={entry.name}
                className="max-h-64 rounded-lg object-contain"
              />
            </div>
          ) : preview?.kind === 'audio' && preview.url ? (
            <div className="p-4">
              <div className="text-[12px] text-[var(--ink-secondary)] mb-2">音频直出试听</div>
              <audio controls src={preview.url} className="w-full h-9" />
            </div>
          ) : preview?.kind === 'video' && preview.url ? (
            <video controls src={preview.url} className="w-full max-h-60 bg-black" />
          ) : preview?.kind === 'pdf' && preview.url ? (
            <iframe
              src={preview.url}
              title={entry.name}
              className="w-full h-64 border-0 bg-white"
            />
          ) : preview?.kind === 'text' ? (
            <div className="p-3">
              <pre className="text-[11.5px] leading-relaxed font-mono-num text-[var(--ink-primary)] max-h-60 overflow-auto whitespace-pre-wrap break-all m-0">
                {preview.content}
              </pre>
              {preview.truncated && (
                <div className="mt-2 pt-2 border-t border-[var(--border-subtle)] text-[11px] text-[var(--ink-muted)]">
                  仅预览前 64 KB，点击上方「默认程序打开」查看完整内容
                </div>
              )}
            </div>
          ) : preview?.kind === 'project' ? (
            <div className="p-3">
              <div className="text-[11.5px] font-medium text-[var(--ink-secondary)] mb-2">
                工程顶层结构预览（共 {entry.project_file_count} 个内部文件）
              </div>
              <div className="max-h-52 overflow-y-auto space-y-1">
                {(preview.children || []).map((c) => (
                  <div
                    key={c.name}
                    className="flex items-center gap-2 text-[12px] text-[var(--ink-primary)] py-0.5"
                  >
                    {c.is_dir ? (
                      <Folder className="w-3.5 h-3.5 text-[var(--amber)] shrink-0" />
                    ) : (
                      <File className="w-3.5 h-3.5 text-[var(--ink-muted)] shrink-0" />
                    )}
                    <span className="truncate font-mono-num">{c.name}</span>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <div className="px-4 py-6 text-center text-[12px] text-[var(--ink-muted)]">
              {preview?.reason || '该格式暂不支持内嵌预览'}
            </div>
          )}
        </div>

        {/* Metadata Table */}
        <div className="space-y-2 text-[12.5px]">
          <div className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
            原始档案信息（只读）
          </div>
          <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] divide-y divide-[var(--border-subtle)]">
            <div className="px-3.5 py-2.5 flex items-start justify-between gap-3">
              <span className="text-[var(--ink-muted)] shrink-0">完整路径</span>
              <div className="flex items-start gap-1.5 min-w-0">
                <span className="font-mono-num text-[11.5px] text-[var(--ink-primary)] break-all text-right">
                  {entry.path}
                </span>
                <button
                  onClick={handleCopyPath}
                  title="复制路径"
                  className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] shrink-0 cursor-pointer"
                >
                  {copied ? (
                    <Check className="w-3.5 h-3.5 text-[var(--forest)]" />
                  ) : (
                    <Copy className="w-3.5 h-3.5" />
                  )}
                </button>
              </div>
            </div>
            <div className="px-3.5 py-2 flex items-center justify-between">
              <span className="text-[var(--ink-muted)]">所属挂载</span>
              <span className="text-[var(--ink-primary)]">{entry.mount_name}</span>
            </div>
            <div className="px-3.5 py-2 flex items-center justify-between">
              <span className="text-[var(--ink-muted)]">文件体积</span>
              <span className="font-mono-num text-[var(--ink-primary)]">
                {formatBytes(entry.size)}
              </span>
            </div>
            <div className="px-3.5 py-2 flex items-center justify-between">
              <span className="text-[var(--ink-muted)]">修改时间</span>
              <span className="font-mono-num text-[var(--ink-primary)]">
                {formatDateTime(entry.mtime)}
              </span>
            </div>
          </div>
        </div>

        {/* Multi-dimensional Tags */}
        <div className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              多维虚拟标签
            </span>
            <span className="text-[11px] text-[var(--ink-muted)]">点击切换绑定</span>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {allTags.map((t) => {
              const active = assignedTagIds.has(t.id)
              return (
                <button
                  key={t.id}
                  onClick={() => handleToggleTag(t.id)}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-[12px] border transition-all cursor-pointer ${
                    active
                      ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)] font-medium'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)]'
                  }`}
                >
                  <TagIcon className="w-3 h-3" style={{ color: t.color }} />
                  <span>{t.name}</span>
                </button>
              )
            })}
          </div>

          <form onSubmit={handleCreateAndBindTag} className="flex items-center gap-1.5 pt-1">
            <div className="flex items-center gap-1 px-1.5 py-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
              {TAG_PALETTE.map((c) => (
                <button
                  key={c}
                  type="button"
                  onClick={() => setNewTagColor(c)}
                  className={`w-3.5 h-3.5 rounded-full cursor-pointer transition-transform ${
                    newTagColor === c ? 'scale-125 ring-2 ring-[var(--ink-primary)]/40' : ''
                  }`}
                  style={{ backgroundColor: c }}
                />
              ))}
            </div>
            <input
              type="text"
              value={newTagName}
              onChange={(e) => setNewTagName(e.target.value)}
              placeholder="新建标签..."
              className="flex-1 min-w-0 h-8 px-2.5 rounded-lg text-[12px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              className="h-8 px-2.5 rounded-lg bg-[var(--bg-hover)] hover:bg-[var(--accent)] hover:text-white text-[var(--ink-primary)] text-[12px] transition-colors cursor-pointer flex items-center gap-1"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>添加</span>
            </button>
          </form>
        </div>

        {/* Local Note */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              档案备注（不修改原文件）
            </span>
            {savingNote && <span className="text-[11px] text-[var(--accent)]">保存中...</span>}
          </div>
          <textarea
            rows={3}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            onBlur={handleSaveNote}
            placeholder="写点方便以后检索的线索，例如项目背景、来源链接或用途..."
            className="w-full p-3 rounded-xl text-[12.5px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--accent)] resize-none"
          />
        </div>
      </div>
    </aside>
  )
}
