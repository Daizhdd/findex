import { useEffect, useRef, useState } from 'react'
import {
  ArrowDown, ArrowUp, Bot, Bookmark, ChevronDown, Ellipsis, FileSpreadsheet, FolderOutput, FolderPlus, LayoutGrid, Sparkles,
  Command, List, Moon, PanelLeft, RefreshCw, Search, SlidersHorizontal, Sun, X,
} from 'lucide-react'
import type { AgentConnection } from './agentTypes'
import './agentWorkbench.css'

interface TopBarProps {
  title: string
  subtitle: string
  search: string
  filtered: boolean
  onOpenFilters: () => void
  onOpenSearchTools: () => void
  onCommands: () => void
  onInventory: () => void
  onSearchChange: (val: string) => void
  viewMode: 'grid' | 'list'
  onViewModeChange: (mode: 'grid' | 'list') => void
  sortBy: 'mtime' | 'size' | 'name'
  sortDir: 'asc' | 'desc'
  onSortChange: (sortBy: 'mtime' | 'size' | 'name', sortDir: 'asc' | 'desc') => void
  theme: 'light' | 'dark'
  onToggleTheme: () => void
  onScanAll: () => void
  scanning: boolean
  onOpenMountModal: () => void
  onOpenMirrorModal: () => void
  onOpenAgent: () => void
  onOpenAI: () => void
  agentConnection: AgentConnection
  pendingProposals: number
  health: boolean
  hasMounts: boolean
  narrow: boolean
  sidebarOpen: boolean
  onToggleSidebar: () => void
  shortcutsEnabled: boolean
  busy: boolean
}

export function TopBar({
  title, subtitle, search, onSearchChange, filtered, onOpenFilters, onOpenSearchTools, viewMode, onViewModeChange,
  sortBy, sortDir, onSortChange, theme, onToggleTheme, onScanAll, scanning,
  onOpenMountModal, onOpenMirrorModal, health, hasMounts,
  onOpenAgent, onOpenAI, onInventory, agentConnection, pendingProposals,
  narrow, sidebarOpen, onToggleSidebar, shortcutsEnabled, busy, onCommands,
}: TopBarProps) {
  const showFileControls = hasMounts && !health
  const inputRef = useRef<HTMLInputElement>(null)
  const menu = useRef<HTMLDivElement>(null)
  const menuTrigger = useRef<HTMLButtonElement>(null)
  const [more, setMore] = useState(false)
  const themeLabel = theme === 'light' ? '切换到深色' : '切换到浅色'
  const sidebarLabel = sidebarOpen ? '收起侧边栏' : '展开侧边栏'
  const direction = sortDir === 'desc' ? '当前降序，切换为升序' : '当前升序，切换为降序'

  useEffect(() => {
    if (!more) return
    const closeOutside = (e: Event) => {
      if (!menu.current?.contains(e.target as Node)) setMore(false)
    }
    const close = () => setMore(false)
    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('focusin', closeOutside)
    window.addEventListener('resize', close)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('focusin', closeOutside)
      window.removeEventListener('resize', close)
    }
  }, [more])

  function perform(action: () => void) {
    if (more) {
      setMore(false)
      menuTrigger.current?.focus()
    }
    action()
  }

  useEffect(() => {
    if (!shortcutsEnabled) return
    const keydown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || e.altKey || e.shiftKey) return
      const target = e.target instanceof HTMLElement ? e.target : null
      if (target?.closest('dialog, [role="dialog"], select, textarea, audio, video') || target?.isContentEditable) return
      if (target?.tagName === 'INPUT' && target !== inputRef.current) return
      if (more && e.key === 'Escape') {
        e.preventDefault()
        setMore(false)
        menuTrigger.current?.focus()
        return
      }
      const mod = e.ctrlKey || e.metaKey
      if (mod && e.key.toLowerCase() === 'b' && !e.repeat && target !== inputRef.current) {
        e.preventDefault()
        setMore(false)
        onToggleSidebar()
        return
      }
      const find = !mod && e.key === '/' && target !== inputRef.current
      if (find && inputRef.current) {
        e.preventDefault()
        setMore(false)
        inputRef.current.focus()
        inputRef.current.select()
      }
    }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [shortcutsEnabled, more, onToggleSidebar])

  return (
    <header className="shrink-0">
      <div className="flex h-[66px] items-center gap-3 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-[var(--gutter)] max-sm:h-[60px] max-sm:gap-1.5">
        <button className="shell-icon -ml-2" aria-label={sidebarLabel} title={sidebarLabel + ' (Ctrl+B)'}
          aria-expanded={sidebarOpen} aria-controls={sidebarOpen ? 'sidebar' : undefined}
          aria-keyshortcuts="Control+B Meta+B" onClick={onToggleSidebar}>
          <PanelLeft size={18} />
        </button>

        {showFileControls ? (
          <div className="flex h-9 min-w-0 max-w-[480px] flex-1 items-center gap-2 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-canvas)] pl-3 pr-1 transition-[box-shadow,border-color] focus-within:border-[var(--accent)] focus-within:ring-[3px] focus-within:ring-[var(--accent-ring)] max-sm:h-[38px]">
            <button type="button" className="flex shrink-0 cursor-pointer items-center text-[var(--ink-muted)] hover:text-[var(--accent)]"
              aria-label="搜索范围与正文索引" title="搜索范围、常用搜索与正文索引" aria-haspopup="dialog" onClick={onOpenSearchTools}>
              <Search size={16} /><ChevronDown size={12} />
            </button>
            <input
              ref={inputRef}
              type="text"
              inputMode="search"
              autoComplete="off"
              aria-keyshortcuts="/"
              aria-label="搜索文件名、拼音全拼/首字母、路径、摘要、备注或标签"
              title="搜索文件名、拼音、路径、摘要、备注或标签，也可粘贴资源管理器复制的多条带引号路径 (/)"
              value={search}
              onPaste={(e) => {
                const raw = e.clipboardData.getData('text/plain').trim()
                if (!raw.startsWith('"') || !/[\r\n]/.test(raw)) return
                const input = e.currentTarget
                e.preventDefault()
                const pasted = raw.replace(/[\r\n]+/g, ' ')
                onSearchChange(search.slice(0, input.selectionStart ?? 0) + pasted + search.slice(input.selectionEnd ?? search.length))
              }}
              onChange={(e) => onSearchChange(e.target.value)}
              onKeyDown={(e) => {
                if (e.nativeEvent.isComposing) return
                if (e.key === 'Escape') {
                  e.preventDefault()
                  if (search) onSearchChange('')
                  else e.currentTarget.blur()
                } else if (e.key === 'Enter' && !busy) {
                  document.querySelector<HTMLElement>('main [data-file-primary]')?.focus()
                }
              }}
              placeholder={narrow ? '搜索档案或拼音' : '搜索文件、拼音、路径、摘要、备注或标签…'}
              className="min-w-0 flex-1 bg-transparent text-[13px] placeholder:text-[var(--ink-muted)] focus:outline-none"
            />
            {search ? (
              <button aria-label="清除搜索" title="清除搜索 (Esc)"
                className="shell-icon size-7 rounded-md"
                onClick={() => { onSearchChange(''); inputRef.current?.focus() }}>
                <X size={15} />
              </button>
            ) : (
              <kbd className="shell-key max-md:hidden">/</kbd>
            )}
            <button type="button" aria-haspopup="dialog" aria-label="高级筛选"
              title={filtered ? '编辑高级筛选' : '高级筛选'} onClick={onOpenFilters}
              className={`shell-button h-7 gap-1 rounded-md px-2 text-[12px] max-sm:w-7 max-sm:px-0 ${filtered ? 'bg-[var(--accent-soft)] text-[var(--accent)]' : ''}`}>
              <SlidersHorizontal size={15} />
              <span className="max-lg:hidden">筛选</span>
            </button>
          </div>
        ) : (
          <span className="truncate text-[13px] text-[var(--ink-secondary)]">拾序 · 本地档案库</span>
        )}

        <button className="shell-button ml-auto shrink-0 max-lg:w-8 max-lg:px-0" onClick={onCommands}
          title="命令面板 (Ctrl+K)" aria-label="命令面板" aria-keyshortcuts="Control+K Meta+K" aria-haspopup="dialog">
          <Command size={16} /><kbd className="shell-key max-lg:hidden">Ctrl K</kbd>
        </button>
        <div ref={menu} className="relative shrink-0">
          <button
            className="shell-icon sm:hidden"
            title="更多操作" aria-label="更多操作" aria-expanded={more} aria-controls="toolbar-actions"
            onClick={() => setMore(!more)}
          >
            <Ellipsis size={20} />
          </button>
          <div id="toolbar-actions" className={more ? 'toolbar-actions flex' : 'toolbar-actions hidden sm:flex'}>
            {showFileControls && (
              <button className="shell-button" onClick={() => perform(onOpenMirrorModal)}
                title="预览并导出当前筛选的全部匹配项" aria-label="导出镜像">
                <FolderOutput size={16} />
                <span className="sm:max-[1050px]:hidden">导出镜像</span>
              </button>
            )}
            {hasMounts && (
              <button className="shell-button" onClick={() => perform(onScanAll)} disabled={scanning}
                title="重新扫描全部挂载目录" aria-label="同步索引">
                <RefreshCw size={15} className={scanning ? 'animate-spin text-[var(--accent)]' : ''} />
                <span className="sm:max-[1050px]:hidden">{scanning ? '同步中…' : '同步索引'}</span>
              </button>
            )}
            <button className="shell-button" title={themeLabel} aria-label={themeLabel} onClick={() => perform(onToggleTheme)}>
              {theme === 'light' ? <Moon size={16} /> : <Sun size={16} />}
              <span className="sm:hidden">{themeLabel}</span>
            </button>
            <button className="shell-button" onClick={() => perform(onOpenAI)} aria-haspopup="dialog" title="智能整理" aria-label="智能整理">
              <Sparkles size={17} className="text-[var(--forest)]" />
              <span className="sm:max-[1280px]:hidden">智能整理</span>
            </button>
            <button className="shell-button agent-entry" onClick={() => perform(onOpenAgent)} aria-haspopup="dialog"
              aria-label={`Agent / MCP${pendingProposals ? `，${pendingProposals} 个待审批提案` : ''}`}
              title={`Agent / MCP · ${agentConnection === 'connected' ? '实时同步中' : agentConnection === 'connecting' ? '正在连接' : '正在重连'}`}>
              <span className="relative">
                <Bot size={18} />
                {agentConnection === 'connected' && <span className="agent-online" />}
              </span>
              <span className="sm:max-[1120px]:hidden">Agent / MCP</span>
              {pendingProposals > 0 && <span className="agent-count">{pendingProposals > 99 ? '99+' : pendingProposals}</span>}
            </button>
          </div>
        </div>
        <button className="shell-button primary max-[460px]:w-[38px]"
          onClick={onOpenMountModal} title="挂载目录" aria-label="挂载目录">
          <FolderPlus size={17} className="shrink-0" />
          <span className="max-[460px]:hidden">挂载目录</span>
        </button>
      </div>

      {(hasMounts || health) && (
        <div className="flex items-center justify-between gap-3 px-[var(--gutter)] pt-5 max-sm:pt-3">
          <div className="flex min-w-0 items-baseline gap-x-3 max-[1120px]:flex-col">
            <h1 className="max-w-full truncate text-[23px] font-semibold tracking-tight max-sm:text-[19px]" title={title}>
              {title}
            </h1>
            {subtitle && (
              <span role="status" className="min-w-0 max-w-full truncate text-[12.5px] text-[var(--ink-muted)] tabular-nums max-sm:text-[11px]" title={subtitle}>
                {subtitle}
              </span>
            )}
          </div>

          {showFileControls && (
            <div className="flex shrink-0 items-center gap-3 max-sm:gap-1">
              <button className="shell-button max-sm:px-1" disabled={busy} onClick={onInventory} aria-label="导出档案清单" title="导出全部匹配或选中项为 CSV">
                <FileSpreadsheet size={16}/><span className="max-[1150px]:hidden">导出清单</span>
              </button>
              <button className="shell-button" onClick={onOpenSearchTools} aria-label="搜索工具" title="保存搜索或启用正文索引">
                <Bookmark size={15} /><span className="max-[1100px]:hidden">搜索工具</span>
              </button>
              <div className="flex items-center gap-0.5">
                <div className="relative">
                  <select
                    aria-label="排序方式"
                    value={sortBy}
                    onChange={(e) => onSortChange(e.target.value as TopBarProps['sortBy'], sortDir)}
                    className="h-8 appearance-none rounded-lg bg-transparent pl-2 pr-6 text-[12.5px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] max-sm:h-9 max-[480px]:pl-1 max-[480px]:pr-4 max-[480px]:text-[12px]"
                  >
                    <option value="mtime">修改时间</option>
                    <option value="size">文件大小</option>
                    <option value="name">文件名称</option>
                  </select>
                  <ChevronDown size={13} className="pointer-events-none absolute top-1/2 right-1.5 -translate-y-1/2 text-[var(--ink-muted)] max-[480px]:right-0" />
                </div>
                <button aria-label={direction} onClick={() => onSortChange(sortBy, sortDir === 'desc' ? 'asc' : 'desc')}
                  className="shell-icon w-7" title={direction}>
                  {sortDir === 'desc' ? <ArrowDown size={15} /> : <ArrowUp size={15} />}
                </button>
              </div>
              <div className="flex rounded-[9px] bg-[var(--bg-hover)] p-[3px]" role="group" aria-label="档案视图">
                {(['grid', 'list'] as const).map((mode) => {
                  const label = mode === 'grid' ? '网格视图' : '列表视图'
                  return (
                    <button key={mode} aria-label={label} title={label} aria-pressed={mode === viewMode}
                      className="shell-icon h-7 w-9 rounded-[6px] aria-pressed:bg-[var(--bg-elevated)] aria-pressed:text-[var(--ink-primary)] aria-pressed:shadow-[var(--shadow-card)] max-sm:size-8"
                      onClick={() => onViewModeChange(mode)}>
                      {mode === 'grid' ? <LayoutGrid size={16} /> : <List size={17} />}
                    </button>
                  )
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </header>
  )
}
