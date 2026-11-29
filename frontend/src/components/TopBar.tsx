import { useEffect, useRef } from 'react'
import {
  ArrowDownUp,
  FolderOutput,
  FolderPlus,
  LayoutGrid,
  List,
  Moon,
  RefreshCw,
  Search,
  Sun,
  X,
} from 'lucide-react'

interface TopBarProps {
  title: string
  subtitle: string
  search: string
  onSearchChange: (val: string) => void
  viewMode: 'grid' | 'list'
  onViewModeChange: (mode: 'grid' | 'list') => void
  sortBy: 'mtime' | 'size' | 'name'
  sortDir: 'asc' | 'desc'
  onSortChange: (sortBy: 'mtime' | 'size' | 'name', sortDir: 'asc' | 'desc') => void
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  onScanAll: () => void
  isScanningAll: boolean
  onOpenMountModal: () => void
  onOpenMirrorModal: () => void
  showFileControls: boolean
}

export function TopBar({
  title,
  subtitle,
  search,
  onSearchChange,
  viewMode,
  onViewModeChange,
  sortBy,
  sortDir,
  onSortChange,
  theme,
  onToggleTheme,
  onScanAll,
  isScanningAll,
  onOpenMountModal,
  onOpenMirrorModal,
  showFileControls,
}: TopBarProps) {
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        inputRef.current?.focus()
      } else if (
        e.key === '/' &&
        document.activeElement?.tagName !== 'INPUT' &&
        document.activeElement?.tagName !== 'TEXTAREA'
      ) {
        e.preventDefault()
        inputRef.current?.focus()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  return (
    <header className="h-[60px] shrink-0 px-6 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] flex items-center justify-between gap-4">
      {/* Left Title */}
      <div className="min-w-0 flex items-baseline gap-2.5">
        <h1 className="font-display text-[18px] font-semibold text-[var(--ink-primary)] truncate">
          {title}
        </h1>
        <span className="text-[12px] text-[var(--ink-muted)] truncate hidden sm:inline">
          {subtitle}
        </span>
      </div>

      {/* Center Search */}
      {showFileControls && (
        <div className="flex-1 max-w-md relative">
          <Search className="w-4 h-4 text-[var(--ink-muted)] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            ref={inputRef}
            type="text"
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="搜索文件名、路径、备注或标签... ( / )"
            className="w-full h-9 pl-9 pr-8 rounded-lg text-[13px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] placeholder:text-[var(--ink-muted)] focus:outline-none focus:border-[var(--accent)] focus:ring-2 focus:ring-[var(--accent-ring)] transition-all"
          />
          {search && (
            <button
              onClick={() => onSearchChange('')}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--ink-muted)] hover:text-[var(--ink-primary)] cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
        </div>
      )}

      {/* Right Controls */}
      <div className="flex items-center gap-2 shrink-0">
        {showFileControls && (
          <>
            <div className="hidden md:flex items-center gap-1 px-2 h-8 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[12px] text-[var(--ink-secondary)]">
              <ArrowDownUp className="w-3.5 h-3.5 text-[var(--ink-muted)]" />
              <select
                value={sortBy}
                onChange={(e) => onSortChange(e.target.value as 'mtime' | 'size' | 'name', sortDir)}
                className="bg-transparent focus:outline-none cursor-pointer pr-1"
              >
                <option value="mtime">修改时间</option>
                <option value="size">文件体积</option>
                <option value="name">名称排序</option>
              </select>
              <button
                onClick={() => onSortChange(sortBy, sortDir === 'desc' ? 'asc' : 'desc')}
                className="px-1 text-[11px] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] cursor-pointer"
                title={sortDir === 'desc' ? '当前降序，点击切换升序' : '当前升序，点击切换降序'}
              >
                {sortDir === 'desc' ? '↓' : '↑'}
              </button>
            </div>

            <div className="flex items-center p-0.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
              <button
                onClick={() => onViewModeChange('grid')}
                title="卡片网格视图"
                className={`p-1.5 rounded-md transition-colors cursor-pointer ${
                  viewMode === 'grid'
                    ? 'bg-[var(--bg-elevated)] text-[var(--accent)] shadow-xs'
                    : 'text-[var(--ink-muted)] hover:text-[var(--ink-primary)]'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
              </button>
              <button
                onClick={() => onViewModeChange('list')}
                title="紧凑列表视图"
                className={`p-1.5 rounded-md transition-colors cursor-pointer ${
                  viewMode === 'list'
                    ? 'bg-[var(--bg-elevated)] text-[var(--accent)] shadow-xs'
                    : 'text-[var(--ink-muted)] hover:text-[var(--ink-primary)]'
                }`}
              >
                <List className="w-3.5 h-3.5" />
              </button>
            </div>

            <button
              onClick={onOpenMirrorModal}
              title="将当前虚拟分类导出为 Windows 无损镜像文件夹"
              className="hidden lg:inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)] text-[12px] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer"
            >
              <FolderOutput className="w-3.5 h-3.5" />
              <span>无损镜像</span>
            </button>
          </>
        )}

        <button
          onClick={onScanAll}
          disabled={isScanningAll}
          title="重新扫描全部挂载目录"
          className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)] text-[12px] text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer disabled:opacity-50"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isScanningAll ? 'animate-spin text-[var(--accent)]' : ''}`} />
          <span className="hidden sm:inline">同步索引</span>
        </button>

        <button
          onClick={onOpenMountModal}
          className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[12px] font-medium transition-colors cursor-pointer"
        >
          <FolderPlus className="w-3.5 h-3.5" />
          <span>挂载目录</span>
        </button>

        <button
          onClick={onToggleTheme}
          title={theme === 'light' ? '切换到炭墨暗色主题' : '切换到暖岩纸白主题'}
          className="w-8 h-8 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] hover:border-[var(--border-strong)] flex items-center justify-center text-[var(--ink-secondary)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer"
        >
          {theme === 'light' ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
        </button>
      </div>
    </header>
  )
}
