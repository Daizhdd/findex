import {
  Activity,
  FolderPlus,
  HardDrive,
  Layers,
  Plus,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Star,
  Tag,
  Trash2,
} from 'lucide-react'
import type { NavSection, OverviewData } from '../types'
import { CATEGORY_STYLE, formatBytes } from '../utils'
import { CategoryIcon } from './CategoryIcon'

interface SidebarProps {
  overview: OverviewData | null
  activeNav: NavSection
  onSelectNav: (nav: NavSection) => void
  onOpenMountModal: () => void
  onOpenCollectionModal: () => void
  onScanMount: (mountId: number) => void
  onDeleteMount: (mountId: number, name: string) => void
  onDeleteCollection: (collectionId: number, name: string) => void
  scanningMountId: number | null
}

const ORDERED_CATEGORIES = [
  'project',
  'image',
  'document',
  'design',
  'code',
  'video',
  'audio',
  'archive',
  'installer',
  'other',
]

export function Sidebar({
  overview,
  activeNav,
  onSelectNav,
  onOpenMountModal,
  onOpenCollectionModal,
  onScanMount,
  onDeleteMount,
  onDeleteCollection,
  scanningMountId,
}: SidebarProps) {
  const stats = overview?.stats
  const catMap = new Map((stats?.categories || []).map((c) => [c.category, c]))
  const watcher = overview?.watcher

  const itemClass = (isActive: boolean) =>
    `group w-full flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg text-[13px] transition-colors cursor-pointer ${
      isActive
        ? 'bg-[var(--bg-active)] text-[var(--accent)] font-medium'
        : 'text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]'
    }`

  return (
    <aside className="w-[258px] shrink-0 h-full flex flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-sidebar)] select-none">
      {/* Brand Header */}
      <div className="px-4 pt-4 pb-3 border-b border-[var(--border-subtle)]">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-[var(--accent)] text-white flex items-center justify-center shadow-sm">
              <Layers className="w-4 h-4" />
            </div>
            <div>
              <div className="flex items-baseline gap-1.5">
                <span className="font-display text-[17px] font-semibold tracking-tight text-[var(--ink-primary)]">
                  拾序
                </span>
                <span className="text-[11px] uppercase tracking-widest text-[var(--ink-muted)] font-medium">
                  Findex
                </span>
              </div>
              <div className="text-[11px] text-[var(--ink-muted)] flex items-center gap-1.5 mt-0.5">
                <span
                  className={`inline-block w-1.5 h-1.5 rounded-full ${
                    watcher?.running ? 'bg-[var(--forest)]' : 'bg-[var(--ink-muted)]'
                  }`}
                />
                <span>
                  {watcher?.running
                    ? `零侵入监听中 · ${watcher.watched_mounts} 目录`
                    : '零侵入只读索引'}
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Scrollable Navigation */}
      <div className="flex-1 overflow-y-auto px-3 py-3 space-y-5">
        {/* Core Views */}
        <div className="space-y-0.5">
          <button
            onClick={() => onSelectNav({ type: 'all' })}
            className={itemClass(activeNav.type === 'all')}
          >
            <span className="flex items-center gap-2.5 truncate">
              <HardDrive className="w-4 h-4 shrink-0" />
              <span className="truncate">全部纳管档案</span>
            </span>
            <span className="font-mono-num text-[11px] text-[var(--ink-muted)]">
              {stats?.total_entries ?? 0}
            </span>
          </button>

          <button
            onClick={() => onSelectNav({ type: 'starred' })}
            className={itemClass(activeNav.type === 'starred')}
          >
            <span className="flex items-center gap-2.5 truncate">
              <Star className="w-4 h-4 shrink-0" />
              <span className="truncate">星标收藏</span>
            </span>
            <span className="font-mono-num text-[11px] text-[var(--ink-muted)]">
              {stats?.starred_count ?? 0}
            </span>
          </button>

          <button
            onClick={() => onSelectNav({ type: 'health' })}
            className={itemClass(activeNav.type === 'health')}
          >
            <span className="flex items-center gap-2.5 truncate">
              <Activity className="w-4 h-4 shrink-0" />
              <span className="truncate">无损体检中心</span>
            </span>
            <span className="text-[10px] px-1.5 py-0.5 rounded bg-[var(--forest-soft)] text-[var(--forest)] font-medium">
              安全
            </span>
          </button>
        </div>

        {/* Auto Categories */}
        <div>
          <div className="px-2.5 mb-1.5 flex items-center justify-between">
            <span className="text-[11px] font-semibold tracking-wider uppercase text-[var(--ink-muted)]">
              虚拟自动分类
            </span>
          </div>
          <div className="space-y-0.5">
            {ORDERED_CATEGORIES.map((cat) => {
              const stat = catMap.get(cat)
              const count = stat?.count ?? 0
              if (count === 0 && (stats?.total_entries ?? 0) > 0 && cat === 'other') return null
              const style = CATEGORY_STYLE[cat] || CATEGORY_STYLE.other
              const isActive = activeNav.type === 'category' && activeNav.category === cat
              return (
                <button
                  key={cat}
                  onClick={() => onSelectNav({ type: 'category', category: cat })}
                  className={itemClass(isActive)}
                >
                  <span className="flex items-center gap-2.5 truncate">
                    <span style={{ color: isActive ? 'var(--accent)' : style.colorVar }}>
                      <CategoryIcon category={cat} className="w-4 h-4 shrink-0" />
                    </span>
                    <span className="truncate">{style.label}</span>
                  </span>
                  <span className="font-mono-num text-[11px] text-[var(--ink-muted)]">
                    {count}
                  </span>
                </button>
              )
            })}
          </div>
        </div>

        {/* Smart Collections */}
        <div>
          <div className="px-2.5 mb-1.5 flex items-center justify-between">
            <span className="text-[11px] font-semibold tracking-wider uppercase text-[var(--ink-muted)]">
              智能合集
            </span>
            <button
              onClick={onOpenCollectionModal}
              title="新建智能合集"
              className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="space-y-0.5">
            {(overview?.collections || []).map((col) => {
              const isActive =
                activeNav.type === 'collection' && activeNav.collectionId === col.id
              return (
                <div key={col.id} className="relative group/col flex items-center">
                  <button
                    onClick={() => onSelectNav({ type: 'collection', collectionId: col.id })}
                    className={itemClass(isActive)}
                    title={col.description || col.name}
                  >
                    <span className="flex items-center gap-2.5 truncate">
                      <Sparkles className="w-3.5 h-3.5 shrink-0 opacity-80" />
                      <span className="truncate">{col.name}</span>
                    </span>
                    <span className="font-mono-num text-[11px] text-[var(--ink-muted)] group-hover/col:opacity-0 transition-opacity">
                      {col.count}
                    </span>
                  </button>
                  <button
                    onClick={(e) => {
                      e.stopPropagation()
                      onDeleteCollection(col.id, col.name)
                    }}
                    title="删除合集"
                    className="absolute right-2 opacity-0 group-hover/col:opacity-100 p-1 rounded hover:bg-[var(--crimson-soft)] text-[var(--ink-muted)] hover:text-[var(--crimson)] transition-all cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              )
            })}
          </div>
        </div>

        {/* Tags */}
        {(overview?.tags?.length ?? 0) > 0 && (
          <div>
            <div className="px-2.5 mb-1.5 flex items-center justify-between">
              <span className="text-[11px] font-semibold tracking-wider uppercase text-[var(--ink-muted)]">
                多维标签
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5 px-2">
              {(overview?.tags || []).map((tag) => {
                const isActive = activeNav.type === 'tag' && activeNav.tagId === tag.id
                return (
                  <button
                    key={tag.id}
                    onClick={() => onSelectNav({ type: 'tag', tagId: tag.id })}
                    className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11.5px] border transition-colors cursor-pointer ${
                      isActive
                        ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)] font-medium'
                        : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)]'
                    }`}
                  >
                    <Tag className="w-2.5 h-2.5" style={{ color: tag.color }} />
                    <span>{tag.name}</span>
                    <span className="font-mono-num text-[10px] opacity-65">{tag.count ?? 0}</span>
                  </button>
                )
              })}
            </div>
          </div>
        )}

        {/* Mounted Directories */}
        <div>
          <div className="px-2.5 mb-1.5 flex items-center justify-between">
            <span className="text-[11px] font-semibold tracking-wider uppercase text-[var(--ink-muted)]">
              已挂载目录
            </span>
            <button
              onClick={onOpenMountModal}
              title="挂载新目录"
              className="p-1 rounded hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] hover:text-[var(--ink-primary)] transition-colors cursor-pointer"
            >
              <FolderPlus className="w-3.5 h-3.5" />
            </button>
          </div>
          <div className="space-y-1">
            {(overview?.mounts || []).length === 0 ? (
              <button
                onClick={onOpenMountModal}
                className="w-full px-2.5 py-2 rounded-lg border border-dashed border-[var(--border-strong)] text-[12px] text-[var(--ink-muted)] hover:text-[var(--accent)] hover:border-[var(--accent)] transition-colors text-left cursor-pointer"
              >
                + 挂载第一个本地目录
              </button>
            ) : (
              (overview?.mounts || []).map((m) => {
                const isActive = activeNav.type === 'mount' && activeNav.mountId === m.id
                const isScanning = scanningMountId === m.id
                return (
                  <div
                    key={m.id}
                    className={`group/m rounded-lg transition-colors ${
                      isActive ? 'bg-[var(--bg-active)]' : 'hover:bg-[var(--bg-hover)]'
                    }`}
                  >
                    <div className="flex items-center justify-between px-2.5 py-1.5 gap-1">
                      <button
                        onClick={() => onSelectNav({ type: 'mount', mountId: m.id })}
                        className="flex-1 min-w-0 text-left cursor-pointer"
                        title={m.path}
                      >
                        <div
                          className={`text-[12.5px] truncate ${
                            isActive
                              ? 'text-[var(--accent)] font-medium'
                              : 'text-[var(--ink-primary)]'
                          }`}
                        >
                          {m.name}
                        </div>
                        <div className="text-[10.5px] text-[var(--ink-muted)] font-mono-num truncate">
                          {m.file_count} 文件 · {m.project_count} 工程 · {formatBytes(m.total_size)}
                        </div>
                      </button>
                      <div className="flex items-center gap-0.5 shrink-0 opacity-0 group-hover/m:opacity-100 transition-opacity">
                        <button
                          onClick={() => onScanMount(m.id)}
                          title="重新只读扫描"
                          className="p-1 rounded hover:bg-[var(--bg-surface)] text-[var(--ink-secondary)] cursor-pointer"
                        >
                          <RefreshCw
                            className={`w-3 h-3 ${isScanning ? 'animate-spin text-[var(--accent)]' : ''}`}
                          />
                        </button>
                        <button
                          onClick={() => onDeleteMount(m.id, m.name)}
                          title="移除挂载（不删原文件）"
                          className="p-1 rounded hover:bg-[var(--crimson-soft)] text-[var(--ink-muted)] hover:text-[var(--crimson)] cursor-pointer"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                  </div>
                )
              })
            )}
          </div>
        </div>
      </div>

      {/* Zero-Intrusion Guarantee Footer */}
      <div className="px-4 py-2.5 border-t border-[var(--border-subtle)] bg-[var(--bg-sidebar)] text-[11px] text-[var(--ink-muted)] flex items-center gap-2">
        <ShieldCheck className="w-3.5 h-3.5 text-[var(--forest)] shrink-0" />
        <span className="truncate">原文件零移动 · 引用零破坏</span>
      </div>
    </aside>
  )
}
