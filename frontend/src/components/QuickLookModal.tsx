import { ChevronLeft, ChevronRight, ExternalLink, FolderOpen, X } from 'lucide-react'
import type { KeyboardEvent } from 'react'
import type { EntryItem } from '../types'
import { formatBytes, formatDateTime } from '../utils'
import { Dialog } from './Dialog'
import { FileMark, FilePreview, StarButton } from './FilePreview'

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
  entry, index, total, onClose, onPrev, onNext, onToggleStar, onOpen, onReveal,
}: QuickLookModalProps) {
  const keys = (event: KeyboardEvent<HTMLDialogElement>) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 'f') {
      const search = event.currentTarget.querySelector<HTMLInputElement>('[data-zip-search], [data-text-search]')
      if (search) {
        event.preventDefault()
        search.focus()
        search.select()
      }
    }
    if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return
    const target = event.target as HTMLElement
    if (target.closest('audio,video,iframe,input,textarea,select,[contenteditable]')) return
    if (event.code === 'Space' && !target.closest('button,a')) {
      event.preventDefault()
      if (!event.repeat) onClose()
      return
    }
    if (total <= 1) return
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault()
      if (event.key === 'ArrowLeft') onPrev()
      else onNext()
    } else if (!target.closest('[role="region"]') && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
      event.preventDefault()
      if (event.key === 'ArrowUp') onPrev()
      else onNext()
    }
  }

  return (
    <Dialog kind="look" label={'快速预览：' + entry.name} returnEntryId={entry.id} onClose={onClose} onKeyDown={keys}>
      <header className="fx-header">
        <div className="flex min-w-0 items-center gap-3">
          <div className="hidden sm:block"><FileMark entry={entry} /></div>
          <div className="min-w-0">
            <h2 className="truncate" aria-live="polite" title={entry.name}>{entry.name}</h2>
            <p className="fx-sub truncate" title={entry.path}>
              {formatBytes(entry.size)} · {formatDateTime(entry.mtime)}
              <span className="hidden md:inline"> · {entry.mount_name} / {entry.rel_path}</span>
            </p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <StarButton key={entry.id} entry={entry} onToggle={onToggleStar} />
          <button type="button" className="fx-btn" title="在资源管理器中定位" aria-label="定位原文件" onClick={() => onReveal(entry)}>
            <FolderOpen size={16} /><span className="hidden sm:inline">定位</span>
          </button>
          <button type="button" className="fx-btn fx-main" onClick={() => onOpen(entry)}>
            <ExternalLink size={15} /><span>打开</span>
          </button>
          <button type="button" className="fx-btn fx-icon" aria-label="关闭预览" title="关闭预览 (Esc)" onClick={onClose}>
            <X size={18} />
          </button>
        </div>
      </header>

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-[var(--bg-canvas)]">
        <FilePreview entry={entry} onOpen={onOpen} />
      </div>

      <footer className="fx-footer">
        <div className="flex shrink-0 items-center gap-2" role="group" aria-label="预览导航">
          {total > 1 && <button type="button" className="fx-btn fx-icon fx-outline" aria-label="上一项" title="上一项 (←)" onClick={onPrev}>
            <ChevronLeft size={17} />
          </button>}
          <span className="fx-sub min-w-12 text-center" aria-live="polite">{index + 1} / {Math.max(total, 1)}</span>
          {total > 1 && <button type="button" className="fx-btn fx-icon fx-outline" aria-label="下一项" title="下一项 (→)" onClick={onNext}>
            <ChevronRight size={17} />
          </button>}
        </div>
        <div className="hidden min-w-0 items-center gap-3 md:flex">
          {entry.tags.slice(0, 3).map(tag => (
            <span key={tag.id} className="fx-sub flex min-w-0 items-center gap-1.5">
              <span className="size-2 shrink-0 rounded-full" style={{ background: tag.color }} />
              <span className="truncate">{tag.name}</span>
            </span>
          ))}
          {entry.tags.length > 3 && <span className="fx-sub">+{entry.tags.length - 3}</span>}
        </div>
        <div className="fx-sub flex shrink-0 gap-4">
          {total > 1 && <span className="hidden sm:inline"><kbd>←</kbd> <kbd>→</kbd> 切换</span>}
          <span><kbd>Esc</kbd> 关闭</span>
        </div>
      </footer>
    </Dialog>
  )
}
