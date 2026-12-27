import { useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import {
  Activity, ArchiveRestore, Bookmark, ChartPie, ChevronDown, Copy, Ellipsis, FileSearch, Folder, FolderPlus, Folders, Library,
  History, ListFilter, Pencil, Plus, RefreshCw, Sparkles, Star, Tag, Trash2, X,
} from 'lucide-react'
import type { NavSection, OverviewData, SmartCollection } from '../types'
import { CATEGORY_STYLE, formatBytes, formatRelativeTime } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import { scopeLabel, unpack, type Saved, type SearchState } from './searchState'
import { formatSyncModeShort, MountSyncModeControl, type SyncMode } from './MountSyncModeControl'

interface SidebarProps {
  onMissing: (mid:number)=>void
  onTransfer: (mid?:number)=>void
  onManageTags: () => void
  onAutoRules: () => void
  saved: Saved[]
  onApplySearch: (state: SearchState) => void
  onManageSearch: () => void
  overview: OverviewData | null
  activeNav: NavSection
  onSelectNav: (nav: NavSection) => void
  onOpenMountModal: () => void
  onOpenDiscoveryModal: () => void
  onOpenCollectionModal: (source?: SmartCollection, duplicate?: boolean) => void
  onScanMount: (mountId: number) => void
  onUpdateMountSync: (mountId: number, mode: SyncMode, intervalMinutes: number) => void
  onDeleteMount: (mountId: number, name: string) => void
  onDeleteCollection: (collectionId: number, name: string) => void
  scanningMountId: number | null
  isScanningAll: boolean
  onDismiss?: () => void
}

function Group({ title, action, children }: { title: string; action?: ReactNode; children: ReactNode }) {
  const [open, setOpen] = useState(true)
  const id = useId()
  return (
    <section>
      <div className="flex items-center pr-0.5 text-[var(--ink-muted)]">
        <button
          className="flex h-8 max-[900px]:h-10 flex-1 items-center gap-1.5 pl-2.5 rounded-lg text-[11.5px] font-semibold tracking-wide hover:text-[var(--ink-primary)]"
          aria-controls={id}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {title}
          <ChevronDown size={13} className={open ? '' : '-rotate-90'} />
        </button>
        {action}
      </div>
      <div id={id} hidden={!open} className="space-y-0.5">{children}</div>
    </section>
  )
}

function sameNav(a: NavSection, b: NavSection) {
  if (a.type !== b.type) return false
  switch (a.type) {
    case 'category': return b.type === 'category' && a.category === b.category
    case 'collection': return b.type === 'collection' && a.collectionId === b.collectionId
    case 'mount': return b.type === 'mount' && a.mountId === b.mountId
    case 'tag': return b.type === 'tag' && a.tagId === b.tagId
    default: return true
  }
}

export function Sidebar({
  onMissing,
  onTransfer,
  onManageTags, onAutoRules,
  saved, onApplySearch, onManageSearch,
  overview, activeNav, onSelectNav, onOpenMountModal, onOpenDiscoveryModal, onOpenCollectionModal,
  onScanMount, onUpdateMountSync, onDeleteMount, onDeleteCollection, scanningMountId, isScanningAll, onDismiss,
}: SidebarProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [actionFor, setActionFor] = useState<string | null>(null)
  const { stats, watcher, mounts = [], collections = [], tags = [] } = overview ?? {}
  const categories = new Map(stats?.categories.map((c) => [c.category, c]))
  const visibleCategories = Object.keys(CATEGORY_STYLE).filter(
    (category) => categories.get(category)?.count || sameNav(activeNav, { type: 'category', category }),
  )
  const scanning = scanningMountId !== null || isScanningAll
  const warnings = mounts.some((m) => m.enabled && (m.scan_error || watcher?.errors?.[m.id]))

  // Only the narrow layout mounts a native modal. Tab, Escape, and return focus
  // then follow the platform, including on rotation or switching to desktop.
  useLayoutEffect(() => {
    const el = dialog.current
    el?.showModal()
    return () => el?.close()
  }, [])

  function row(nav: NavSection, name: string, icon: ReactNode, count?: number, title?: string, detail?: string) {
    return (
      <button
        className="nav-row"
        aria-current={sameNav(nav, activeNav) ? 'page' : undefined}
        title={title ?? name}
        onClick={() => {
          setActionFor(null)
          onSelectNav(nav)
        }}
      >
        <span className="shrink-0">{icon}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate">{name}</span>
          {detail && <span className="block truncate text-[11px] font-normal">{detail}</span>}
        </span>
        {count !== undefined && (
          <span className="text-[11.5px] font-normal tabular-nums">{count.toLocaleString()}</span>
        )}
      </button>
    )
  }

  function actions(id: string, name: string, trigger: ReactNode, content: ReactNode) {
    const expanded = actionFor === id
    const label = '管理' + name
    return (
      <div key={id}>
        <div className="flex items-center gap-0.5">
          {trigger}
          <button
            className="shell-icon size-7 text-[var(--ink-muted)] aria-expanded:bg-[var(--bg-hover)]"
            title={label}
            aria-label={label}
            aria-expanded={expanded}
            onClick={() => setActionFor(expanded ? null : id)}
          >
            <Ellipsis size={16} />
          </button>
        </div>
        {expanded && (
          <div className="mt-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-1">
            {content}
          </div>
        )}
      </div>
    )
  }

  const panel = (
    <aside id="sidebar" className="nav-panel flex h-full flex-col select-none border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)]">
      <div className="flex h-[66px] shrink-0 items-center gap-2.5 px-5">
        <svg width="33" height="33" viewBox="0 0 36 36" fill="none" aria-hidden="true">
          <rect width="36" height="36" rx="10" fill="#b74b28" />
          <path d="m8 22 10 5 10-5M8 17.5l10 5 10-5" stroke="#ffeade" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M7.7 13 18 7.6 28.3 13 18 18.3Z" fill="#fff8ec" />
        </svg>
        <span className="font-display text-[21px] font-semibold">拾序</span>
        <span className="mt-1 text-[11px] font-semibold tracking-[.14em] text-[var(--ink-muted)]">FINDEX</span>
        {onDismiss && (
          <button className="shell-icon ml-auto" aria-label="关闭侧边栏" onClick={onDismiss}>
            <X size={18} />
          </button>
        )}
      </div>

      <nav aria-label="档案导航" className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-3 pt-1 pb-6">
        <div className="space-y-0.5">
          {row({ type: 'all' }, '全部档案', <Library size={17} />, stats?.total_entries)}
          {row({ type: 'starred' }, '星标收藏', <Star size={17} />, stats?.starred_count)}
          {row({ type: 'space' }, '空间分析', <ChartPie size={17} />)}
          {row({ type: 'versions' }, '版本家族', <History size={17} />)}
          {row({ type: 'health' }, '无损体检', <Activity size={17} />)}
          {!!mounts.length && <button className="nav-row" onClick={()=>onTransfer()}>
            <ArchiveRestore size={17}/>备份与迁移
          </button>}
        </div>

        {!!saved.length && overview && <Group title="常用搜索" action={
          <button className="shell-icon size-7" onClick={onManageSearch} title="管理常用搜索" aria-label="管理常用搜索">
            <Ellipsis size={16} />
          </button>
        }>
          {saved.slice(0,5).map(item=>{
            const state=unpack(item.params)
            const label=scopeLabel(state.nav,overview)
            return <button className="nav-row disabled:opacity-50" key={item.id} disabled={!label}
              title={label ? label+' · '+state.search : '原范围已移除'} onClick={()=>onApplySearch(state)}>
              <Bookmark size={15}/><span className="truncate">{item.name}</span>
            </button>
          })}
          {saved.length>5 && <button className="nav-row" onClick={onManageSearch}>查看全部 {saved.length} 条搜索</button>}
        </Group>}
        <Group title="挂载目录" action={
          <div className="flex items-center gap-0.5">
            <button
              className="shell-icon size-7 text-[var(--accent)]"
              title="一键收纳本机资料"
              aria-label="一键收纳本机资料"
              onClick={onOpenDiscoveryModal}
            >
              <Sparkles size={15} />
            </button>
            <button className="shell-icon size-7" title="挂载新目录" aria-label="挂载新目录" onClick={onOpenMountModal}>
              <FolderPlus size={16} />
            </button>
          </div>
        }>
          {overview && !mounts.length && (
            <>
              <button className="nav-row text-[var(--accent)]" onClick={onOpenDiscoveryModal}>
                <Sparkles size={16} />一键收纳本机资料
              </button>
              <button className="nav-row text-[var(--ink-muted)]" onClick={onOpenMountModal}>
                <Plus size={16} />添加文件夹
              </button>
            </>
          )}
          {mounts.map((m) => {
            const syncing = scanningMountId === m.id || (m.enabled && isScanningAll)
            const issue = m.scan_error || watcher?.errors?.[m.id]
            const mode: SyncMode = m.sync_mode ?? 'realtime'
            const interval = m.sync_interval_minutes ?? 30
            const syncHint = formatSyncModeShort(mode, interval)
            return actions('m' + m.id, m.name,
              row({ type: 'mount', mountId: m.id }, m.name,
                syncing ? <RefreshCw size={16} className="animate-spin" />
                  : <Folder size={17} className={issue ? 'text-[var(--amber)]' : ''} />,
                undefined, m.path, !m.enabled ? '已停用' : syncing ? '同步中…' : issue ? '同步未完成' : syncHint || undefined),
              <>
                <div className="space-y-1 px-2 py-1.5 text-[11px] text-[var(--ink-muted)]">
                  <p className="break-all select-text">{m.path}</p>
                  <p>{m.file_count} 个文件 · {m.project_count} 个工程 · {formatBytes(m.total_size)}</p>
                  <p>{m.last_scanned_at ? formatRelativeTime(m.last_scanned_at) + '同步' : '尚未完成首次同步'}</p>
                </div>
                <div className="my-1 border-y border-[var(--border-subtle)]">
                  <MountSyncModeControl
                    variant="compact"
                    mode={mode}
                    intervalMinutes={interval}
                    disabled={scanning || !m.enabled}
                    onChange={(nextMode, nextInterval) => onUpdateMountSync(m.id, nextMode, nextInterval)}
                  />
                </div>
                <button className="nav-row" onClick={() => onScanMount(m.id)} disabled={scanning || !m.enabled}>
                  <RefreshCw size={14} />重新扫描
                </button>
                <button className="nav-row" disabled={!m.enabled} onClick={()=>{setActionFor(null);onTransfer(m.id)}}>
                  <ArchiveRestore size={14}/>备份整理记录
                </button>
                <button className="nav-row" disabled={!m.enabled} onClick={()=>{setActionFor(null);onMissing(m.id)}}>
                  <FileSearch size={14}/>查看失联档案
                </button>
                <button className="nav-row text-[var(--crimson)]" disabled={scanning}
                  onClick={() => onDeleteMount(m.id, m.name)}>
                  <Trash2 size={14} />移除挂载
                </button>
              </>,
            )
          })}
        </Group>

        {visibleCategories.length > 0 && (
          <Group title="文件分类">
            {visibleCategories.map((category) => {
              const style = CATEGORY_STYLE[category]
              return (
                <div key={category}>
                  {row({ type: 'category', category }, style.label,
                    <span style={{ color: style.colorVar }}><CategoryIcon category={category} /></span>,
                    categories.get(category)?.count ?? 0)}
                </div>
              )
            })}
          </Group>
        )}

        <Group title="智能合集" action={
          <button className="shell-icon size-7" title="新建智能合集" aria-label="新建智能合集" onClick={() => onOpenCollectionModal()}>
            <Plus size={16} />
          </button>
        }>
          {collections.map((col) => actions('c' + col.id, col.name,
            row({ type: 'collection', collectionId: col.id }, col.name,
              <Folders size={16} />, col.count, col.description || col.name),
            <>
              <button className="nav-row" onClick={() => { setActionFor(null); onOpenCollectionModal(col) }}>
                <Pencil size={14} />编辑合集
              </button>
              <button className="nav-row" onClick={() => { setActionFor(null); onOpenCollectionModal(col, true) }}>
                <Copy size={14} />复制为新合集
              </button>
              <button className="nav-row text-[var(--crimson)]" onClick={() => { setActionFor(null); onDeleteCollection(col.id, col.name) }}>
                <Trash2 size={14} />删除合集
              </button>
            </>,
          ))}
          {overview && !collections.length && (
            <button className="nav-row text-[var(--ink-muted)]" onClick={() => onOpenCollectionModal()}>
              <Plus size={16} />按条件创建
            </button>
          )}
        </Group>

          <Group title="标签" action={<button className="shell-icon size-7" title="标签管理" aria-label="标签管理" onClick={onManageTags}><Pencil size={15}/></button>}>
            <button className="nav-row" onClick={onAutoRules}><ListFilter size={15} />自动规则</button>
            {!tags.length && <button className="nav-row" onClick={onManageTags}><Plus size={14}/>新建标签</button>}
            <div className="flex flex-wrap gap-1.5 px-2 pt-1">
              {tags.map((tag) => (
                <button
                  key={tag.id}
                  title={tag.name}
                  onClick={() => onSelectNav({ type: 'tag', tagId: tag.id })}
                  aria-current={sameNav(activeNav, { type: 'tag', tagId: tag.id }) ? 'page' : undefined}
                  className="inline-flex max-w-full items-center gap-1.5 rounded-md border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1 text-[12px] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] aria-[current]:border-[var(--accent)] aria-[current]:text-[var(--accent)] max-[900px]:min-h-9"
                >
                  <Tag size={12} className="shrink-0" style={{ color: tag.color }} />
                  <span className="truncate">{tag.name}</span>
                  <span className="text-[11px] tabular-nums">{tag.count ?? 0}</span>
                </button>
              ))}
            </div>
          </Group>
      </nav>

      <div className="flex h-10 shrink-0 items-center gap-2.5 border-t border-[var(--border-subtle)] px-5 text-[12px] text-[var(--ink-secondary)]">
        <span className="size-1.5 rounded-full" style={{
          background: warnings ? 'var(--amber)' : watcher?.running && watcher.watched_mounts ? 'var(--forest)' : 'var(--ink-muted)',
        }} />
        <span className="truncate">
          {!watcher ? '本地索引' : scanning || watcher.pending_syncs ? '正在同步索引…' : warnings
            ? '部分目录同步异常' : watcher.running && watcher.watched_mounts
              ? '正在监听 ' + watcher.watched_mounts + ' 个目录' : '本地索引 · 未监听'}
        </span>
      </div>
    </aside>
  )

  return onDismiss ? (
    <dialog ref={dialog} className="nav-dialog" aria-label="侧边栏" onCancel={onDismiss}
      onClick={(e) => { if (e.target === e.currentTarget) onDismiss() }}>
      {panel}
    </dialog>
  ) : (
    <div className="h-full w-[clamp(228px,18vw,244px)] shrink-0">{panel}</div>
  )
}
