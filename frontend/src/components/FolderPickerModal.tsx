import { useEffect, useMemo, useState } from 'react'
import {
  ArrowUp,
  Check,
  ChevronRight,
  ExternalLink,
  Folder,
  HardDrive,
  Monitor,
  Search,
  X,
} from 'lucide-react'
import { api } from '../api'

interface FolderPickerModalProps {
  title?: string
  initialPath?: string
  onSelect: (path: string) => void
  onClose: () => void
}

export function FolderPickerModal({
  title = '选择本地文件夹',
  initialPath = '',
  onSelect,
  onClose,
}: FolderPickerModalProps) {
  const [current, setCurrent] = useState('')
  const [parent, setParent] = useState('')
  const [breadcrumbs, setBreadcrumbs] = useState<{ name: string; path: string }[]>([])
  const [dirs, setDirs] = useState<{ name: string; path: string; is_drive: boolean }[]>([])
  const [quickDirs, setQuickDirs] = useState<{ label: string; path: string }[]>([])
  const [highlighted, setHighlighted] = useState<string>('')
  const [filter, setFilter] = useState('')
  const [loading, setLoading] = useState(false)
  const [nativePicking, setNativePicking] = useState(false)
  const [error, setError] = useState('')

  const loadPath = async (targetPath: string) => {
    setLoading(true)
    setError('')
    setFilter('')
    setHighlighted('')
    try {
      const res = await api.browseDirs(targetPath)
      setCurrent(res.current)
      setParent(res.parent)
      setBreadcrumbs(res.breadcrumbs)
      setDirs(res.dirs)
      setQuickDirs(res.quick_dirs)
    } catch (err) {
      // Fallback to root drive list if initial path doesn't exist
      if (targetPath) {
        try {
          const fallback = await api.browseDirs('')
          setCurrent(fallback.current)
          setParent(fallback.parent)
          setBreadcrumbs(fallback.breadcrumbs)
          setDirs(fallback.dirs)
          setQuickDirs(fallback.quick_dirs)
        } catch {
          setError(err instanceof Error ? err.message : '读取目录失败')
        }
      } else {
        setError(err instanceof Error ? err.message : '读取目录失败')
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadPath(initialPath.trim())
  }, [])

  const filteredDirs = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return dirs
    return dirs.filter((d) => d.name.toLowerCase().includes(q))
  }, [dirs, filter])

  const effectiveSelected = highlighted || current

  const handleNativeDialog = async () => {
    setNativePicking(true)
    setError('')
    try {
      const res = await api.pickDirectory(title, effectiveSelected)
      if (!res.cancelled && res.path) {
        onSelect(res.path)
        onClose()
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : '调用系统原生窗口失败')
    } finally {
      setNativePicking(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[60] bg-black/45 backdrop-blur-[2px] flex items-center justify-center p-4">
      <div
        className="w-full max-w-2xl h-[540px] max-h-[86vh] rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] flex flex-col overflow-hidden animate-modal"
        style={{ boxShadow: 'var(--shadow-modal)' }}
      >
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-[var(--border-subtle)] flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Folder className="w-4 h-4 text-[var(--accent)]" />
            <h3 className="font-display text-[16px] font-semibold text-[var(--ink-primary)]">
              {title}
            </h3>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleNativeDialog}
              disabled={nativePicking}
              title="尝试调用 Windows 原生系统选框"
              className="h-7 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)] text-[11.5px] text-[var(--ink-secondary)] inline-flex items-center gap-1 cursor-pointer disabled:opacity-50"
            >
              <ExternalLink className="w-3 h-3" />
              <span>{nativePicking ? '等待系统窗口...' : '系统窗口'}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1 rounded-lg hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Navigation Toolbar */}
        <div className="px-4 py-2.5 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] flex items-center gap-2">
          <button
            type="button"
            onClick={() => loadPath(parent)}
            disabled={!current || loading}
            title="返回上一级"
            className="w-8 h-8 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] hover:bg-[var(--bg-hover)] flex items-center justify-center text-[var(--ink-secondary)] disabled:opacity-40 cursor-pointer shrink-0"
          >
            <ArrowUp className="w-3.5 h-3.5" />
          </button>

          {/* Breadcrumbs */}
          <div className="flex-1 min-w-0 h-8 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] flex items-center gap-1 overflow-x-auto text-[12px]">
            <button
              type="button"
              onClick={() => loadPath('')}
              className={`shrink-0 inline-flex items-center gap-1 px-1.5 py-0.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer ${
                !current ? 'text-[var(--accent)] font-medium' : 'text-[var(--ink-secondary)]'
              }`}
            >
              <Monitor className="w-3.5 h-3.5" />
              <span>此电脑</span>
            </button>
            {breadcrumbs.map((b, idx) => (
              <div key={b.path} className="flex items-center gap-1 shrink-0">
                <ChevronRight className="w-3 h-3 text-[var(--ink-muted)]" />
                <button
                  type="button"
                  onClick={() => loadPath(b.path)}
                  className={`px-1.5 py-0.5 rounded hover:bg-[var(--bg-hover)] cursor-pointer ${
                    idx === breadcrumbs.length - 1
                      ? 'text-[var(--accent)] font-medium'
                      : 'text-[var(--ink-secondary)]'
                  }`}
                >
                  {b.name}
                </button>
              </div>
            ))}
          </div>

          {/* Filter current folder */}
          <div className="relative w-36 shrink-0 hidden sm:block">
            <Search className="w-3.5 h-3.5 text-[var(--ink-muted)] absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder="筛选目录..."
              className="w-full h-8 pl-7 pr-2 rounded-lg text-[12px] bg-[var(--bg-surface)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
            />
          </div>
        </div>

        {/* Main Split Body */}
        <div className="flex-1 min-h-0 flex overflow-hidden">
          {/* Quick Places Sidebar */}
          <div className="w-36 shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)] p-2 space-y-0.5 overflow-y-auto">
            <div className="px-2 py-1 text-[10.5px] font-semibold uppercase tracking-wider text-[var(--ink-muted)]">
              快捷入口
            </div>
            <button
              type="button"
              onClick={() => loadPath('')}
              className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-[12.5px] text-left cursor-pointer ${
                !current
                  ? 'bg-[var(--bg-active)] text-[var(--accent)] font-medium'
                  : 'text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]'
              }`}
            >
              <HardDrive className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">全部磁盘</span>
            </button>
            {quickDirs.map((q) => (
              <button
                key={q.path}
                type="button"
                onClick={() => loadPath(q.path)}
                title={q.path}
                className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-[12.5px] text-left cursor-pointer ${
                  current === q.path
                    ? 'bg-[var(--bg-active)] text-[var(--accent)] font-medium'
                    : 'text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]'
                }`}
              >
                <Folder className="w-3.5 h-3.5 shrink-0 opacity-80" />
                <span className="truncate">{q.label}</span>
              </button>
            ))}
          </div>

          {/* Directory List */}
          <div className="flex-1 overflow-y-auto p-3">
            {error && (
              <div className="mb-3 p-2.5 rounded-lg bg-[var(--crimson-soft)] text-[var(--crimson)] text-[12px]">
                {error}
              </div>
            )}

            {loading ? (
              <div className="h-full flex items-center justify-center text-[12.5px] text-[var(--ink-muted)]">
                正在读取目录...
              </div>
            ) : filteredDirs.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center text-[12.5px] text-[var(--ink-muted)] gap-1">
                <span>{filter ? '没有匹配的子文件夹' : '该目录下没有子文件夹'}</span>
                {current && !filter && (
                  <span className="text-[11.5px]">可直接点击右下角「选择此文件夹」挂载当前目录</span>
                )}
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                {filteredDirs.map((d) => {
                  const isSel = highlighted === d.path
                  return (
                    <div
                      key={d.path}
                      onClick={() => setHighlighted(d.path)}
                      onDoubleClick={() => loadPath(d.path)}
                      className={`group flex items-center justify-between gap-2 px-3 py-2 rounded-lg border transition-colors cursor-pointer select-none ${
                        isSel
                          ? 'border-[var(--accent)] bg-[var(--accent-soft)]'
                          : 'border-transparent hover:border-[var(--border-subtle)] hover:bg-[var(--bg-canvas)]'
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        {d.is_drive ? (
                          <HardDrive className="w-4 h-4 text-[var(--cobalt)] shrink-0" />
                        ) : (
                          <Folder className="w-4 h-4 text-[var(--amber)] shrink-0" />
                        )}
                        <span className="text-[13px] text-[var(--ink-primary)] truncate" title={d.name}>
                          {d.name}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          loadPath(d.path)
                        }}
                        title="进入此文件夹"
                        className="px-1.5 py-0.5 rounded text-[11px] text-[var(--ink-muted)] hover:text-[var(--accent)] hover:bg-[var(--bg-surface)] opacity-70 group-hover:opacity-100 shrink-0 cursor-pointer"
                      >
                        进入 →
                      </button>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        {/* Footer Confirm */}
        <div className="px-4 py-3 border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)] flex items-center justify-between gap-3">
          <div className="min-w-0 flex-1">
            <div className="text-[10.5px] text-[var(--ink-muted)]">
              单击高亮选中，双击或点「进入」浏览下级目录
            </div>
            <div
              className="text-[12px] font-mono-num text-[var(--ink-primary)] truncate"
              title={effectiveSelected || '请先选择一个磁盘或文件夹'}
            >
              {effectiveSelected || '尚未选择目录'}
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onClose}
              className="h-9 px-3.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[12.5px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              取消
            </button>
            <button
              type="button"
              disabled={!effectiveSelected}
              onClick={() => {
                if (effectiveSelected) {
                  onSelect(effectiveSelected)
                  onClose()
                }
              }}
              className="h-9 px-4 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[12.5px] font-medium inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-45"
            >
              <Check className="w-3.5 h-3.5" />
              <span>选择此文件夹</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
