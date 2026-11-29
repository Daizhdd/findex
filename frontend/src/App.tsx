import { useCallback, useEffect, useMemo, useState } from 'react'
import { FolderPlus, Layers, ShieldCheck, Sparkles } from 'lucide-react'
import { api } from './api'
import { CollectionModal } from './components/CollectionModal'
import { DetailDrawer } from './components/DetailDrawer'
import { FileGrid } from './components/FileGrid'
import { FileList } from './components/FileList'
import { HealthView } from './components/HealthView'
import { MirrorModal } from './components/MirrorModal'
import { MountModal } from './components/MountModal'
import { QuickLookModal } from './components/QuickLookModal'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import type { EntryItem, NavSection, OverviewData } from './types'
import { CATEGORY_STYLE, formatBytes } from './utils'

export default function App() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    const saved = localStorage.getItem('findex-theme')
    return saved === 'dark' ? 'dark' : 'light'
  })
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [activeNav, setActiveNav] = useState<NavSection>({ type: 'all' })
  const [entries, setEntries] = useState<EntryItem[]>([])
  const [totalEntries, setTotalEntries] = useState(0)
  const [loadingEntries, setLoadingEntries] = useState(false)

  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [viewMode, setViewMode] = useState<'grid' | 'list'>('grid')
  const [sortBy, setSortBy] = useState<'mtime' | 'size' | 'name'>('mtime')
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc')

  const [selectedEntry, setSelectedEntry] = useState<EntryItem | null>(null)
  const [quickLookEntry, setQuickLookEntry] = useState<EntryItem | null>(null)
  const [showMountModal, setShowMountModal] = useState(false)
  const [defaultMountPath, setDefaultMountPath] = useState('')
  const [showCollectionModal, setShowCollectionModal] = useState(false)
  const [showMirrorModal, setShowMirrorModal] = useState(false)
  const [scanningMountId, setScanningMountId] = useState<number | null>(null)
  const [isScanningAll, setIsScanningAll] = useState(false)
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('findex-theme', theme)
  }, [theme])

  useEffect(() => {
    const t = setTimeout(() => setDebouncedSearch(search), 180)
    return () => clearTimeout(t)
  }, [search])

  const notify = useCallback((msg: string) => {
    setToast(msg)
  }, [])

  useEffect(() => {
    if (!toast) return
    const t = setTimeout(() => setToast(null), 2600)
    return () => clearTimeout(t)
  }, [toast])

  const fetchOverview = useCallback(async () => {
    try {
      const data = await api.getOverview()
      setOverview(data)
    } catch {
      // backend might be restarting
    }
  }, [])

  const fetchEntries = useCallback(async () => {
    if (activeNav.type === 'health') return
    setLoadingEntries(true)
    try {
      const params: Record<string, string | number | boolean | undefined> = {
        q: debouncedSearch,
        sort_by: sortBy,
        sort_dir: sortDir,
        limit: 200,
      }
      if (activeNav.type === 'category') params.category = activeNav.category
      if (activeNav.type === 'collection') params.collection_id = activeNav.collectionId
      if (activeNav.type === 'tag') params.tag_id = activeNav.tagId
      if (activeNav.type === 'mount') params.mount_id = activeNav.mountId
      if (activeNav.type === 'starred') params.starred = true

      const res = await api.listEntries(params)
      setEntries(res.items)
      setTotalEntries(res.total)
    } catch (err) {
      notify(err instanceof Error ? err.message : '加载文件列表失败')
    } finally {
      setLoadingEntries(false)
    }
  }, [activeNav, debouncedSearch, sortBy, sortDir, notify])

  useEffect(() => {
    fetchOverview()
  }, [fetchOverview])

  useEffect(() => {
    fetchEntries()
  }, [fetchEntries])

  // Gentle periodic refresh to reflect background Watchdog updates
  useEffect(() => {
    const timer = setInterval(() => {
      fetchOverview()
    }, 15000)
    return () => clearInterval(timer)
  }, [fetchOverview])

  const refreshAll = useCallback(async () => {
    await Promise.all([fetchOverview(), fetchEntries()])
  }, [fetchOverview, fetchEntries])

  const handleScanMount = async (mountId: number) => {
    setScanningMountId(mountId)
    try {
      const res = await api.scanMount(mountId)
      notify(
        `同步完成：${res.scanned_files} 文件，${res.folded_projects} 折叠工程 (${res.duration_ms}ms)`,
      )
      await refreshAll()
    } catch (err) {
      notify(err instanceof Error ? err.message : '扫描失败')
    } finally {
      setScanningMountId(null)
    }
  }

  const handleScanAll = async () => {
    setIsScanningAll(true)
    try {
      await api.scanAll()
      notify('全部挂载目录已完成零侵入增量同步')
      await refreshAll()
    } catch (err) {
      notify(err instanceof Error ? err.message : '同步失败')
    } finally {
      setIsScanningAll(false)
    }
  }

  const handleDeleteMount = async (mountId: number, name: string) => {
    if (!confirm(`确定移除挂载「${name}」吗？\n放心，这只会清除索引记录，绝不会删除原文件夹。`)) {
      return
    }
    await api.deleteMount(mountId)
    if (activeNav.type === 'mount' && activeNav.mountId === mountId) {
      setActiveNav({ type: 'all' })
    }
    if (selectedEntry?.mount_id === mountId) setSelectedEntry(null)
    notify(`已移除挂载「${name}」`)
    await refreshAll()
  }

  const handleDeleteCollection = async (collectionId: number, name: string) => {
    if (!confirm(`确定删除智能合集「${name}」吗？原文件不受任何影响。`)) return
    await api.deleteCollection(collectionId)
    if (activeNav.type === 'collection' && activeNav.collectionId === collectionId) {
      setActiveNav({ type: 'all' })
    }
    notify(`已删除智能合集「${name}」`)
    await fetchOverview()
  }

  const handleToggleStar = async (entry: EntryItem) => {
    const updated = await api.updateEntry(entry.id, { starred: !entry.starred })
    setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)))
    if (selectedEntry?.id === updated.id) setSelectedEntry(updated)
    if (quickLookEntry?.id === updated.id) setQuickLookEntry(updated)
    fetchOverview()
  }

  const openQuickLook = useCallback((entry: EntryItem) => {
    setSelectedEntry(entry)
    setQuickLookEntry(entry)
  }, [])

  const stepEntry = useCallback(
    (delta: number, syncQuickLook: boolean) => {
      if (entries.length === 0) return
      const anchor = quickLookEntry || selectedEntry
      const currentIdx = anchor ? entries.findIndex((e) => e.id === anchor.id) : -1
      const nextIdx =
        currentIdx === -1
          ? delta > 0
            ? 0
            : entries.length - 1
          : (currentIdx + delta + entries.length) % entries.length
      const nextItem = entries[nextIdx]
      setSelectedEntry(nextItem)
      if (syncQuickLook) {
        setQuickLookEntry(nextItem)
      }
    },
    [entries, quickLookEntry, selectedEntry],
  )

  // Global QuickLook (Space) & Arrow Key Navigation
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (showMountModal || showCollectionModal || showMirrorModal) return
      if (activeNav.type === 'health') return

      const target = e.target as HTMLElement | null
      const tag = target?.tagName || ''
      const isTyping =
        tag === 'INPUT' ||
        tag === 'TEXTAREA' ||
        tag === 'SELECT' ||
        Boolean(target?.isContentEditable)
      if (isTyping) return

      if (e.code === 'Space' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        // Don't hijack space when native audio/video controls are focused
        if (tag === 'AUDIO' || tag === 'VIDEO') return
        if (entries.length === 0) return
        e.preventDefault()
        if (quickLookEntry) {
          setQuickLookEntry(null)
        } else {
          const toShow = selectedEntry || entries[0]
          setSelectedEntry(toShow)
          setQuickLookEntry(toShow)
        }
        return
      }

      if (e.key === 'Escape') {
        if (quickLookEntry) {
          e.preventDefault()
          setQuickLookEntry(null)
        } else if (selectedEntry) {
          e.preventDefault()
          setSelectedEntry(null)
        }
        return
      }

      if (e.key === 'ArrowRight' || (quickLookEntry && e.key === 'ArrowDown')) {
        if (entries.length === 0) return
        e.preventDefault()
        stepEntry(1, Boolean(quickLookEntry))
        return
      }

      if (e.key === 'ArrowLeft' || (quickLookEntry && e.key === 'ArrowUp')) {
        if (entries.length === 0) return
        e.preventDefault()
        stepEntry(-1, Boolean(quickLookEntry))
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [
    activeNav.type,
    entries,
    quickLookEntry,
    selectedEntry,
    showCollectionModal,
    showMirrorModal,
    showMountModal,
    stepEntry,
  ])

  const handleOpenEntry = async (entry: EntryItem) => {
    try {
      await api.openEntry(entry.id)
      notify(`正在用系统默认程序打开「${entry.name}」`)
    } catch (err) {
      notify(err instanceof Error ? err.message : '打开失败')
    }
  }

  const handleRevealEntry = async (entry: EntryItem) => {
    try {
      await api.revealEntry(entry.id)
      notify(`已在资源管理器定位「${entry.name}」`)
    } catch (err) {
      notify(err instanceof Error ? err.message : '定位失败')
    }
  }

  const headerMeta = useMemo(() => {
    if (activeNav.type === 'health') {
      return { title: '无损体检中心', subtitle: '重复文件哈希查重 · 空间占用 · 受保护工程' }
    }
    if (activeNav.type === 'starred') {
      return { title: '星标收藏', subtitle: `共 ${totalEntries} 项精选档案` }
    }
    if (activeNav.type === 'category') {
      const style = CATEGORY_STYLE[activeNav.category] || CATEGORY_STYLE.other
      return { title: style.label, subtitle: `虚拟分类 · 共 ${totalEntries} 项` }
    }
    if (activeNav.type === 'collection') {
      const col = overview?.collections.find((c) => c.id === activeNav.collectionId)
      return {
        title: col?.name || '智能合集',
        subtitle: col?.description ? `${col.description} · ${totalEntries} 项` : `共 ${totalEntries} 项`,
      }
    }
    if (activeNav.type === 'tag') {
      const tag = overview?.tags.find((t) => t.id === activeNav.tagId)
      return { title: `# ${tag?.name || '标签'}`, subtitle: `多维标签视图 · 共 ${totalEntries} 项` }
    }
    if (activeNav.type === 'mount') {
      const m = overview?.mounts.find((x) => x.id === activeNav.mountId)
      return { title: m?.name || '挂载目录', subtitle: m?.path || '' }
    }
    const sizeStr = formatBytes(overview?.stats?.total_size ?? 0)
    return {
      title: '全部纳管档案',
      subtitle: `${totalEntries} 项条目 · 总计 ${sizeStr}`,
    }
  }, [activeNav, overview, totalEntries])

  const hasMounts = (overview?.mounts?.length ?? 0) > 0

  return (
    <div className="h-screen w-screen overflow-hidden flex bg-[var(--bg-canvas)] text-[var(--ink-primary)]">
      <Sidebar
        overview={overview}
        activeNav={activeNav}
        onSelectNav={(nav) => {
          setActiveNav(nav)
          if (nav.type === 'health') setSelectedEntry(null)
        }}
        onOpenMountModal={() => {
          setDefaultMountPath('')
          setShowMountModal(true)
        }}
        onOpenCollectionModal={() => setShowCollectionModal(true)}
        onScanMount={handleScanMount}
        onDeleteMount={handleDeleteMount}
        onDeleteCollection={handleDeleteCollection}
        scanningMountId={scanningMountId}
      />

      <div className="flex-1 min-w-0 flex flex-col h-full">
        <TopBar
          title={headerMeta.title}
          subtitle={headerMeta.subtitle}
          search={search}
          onSearchChange={setSearch}
          viewMode={viewMode}
          onViewModeChange={setViewMode}
          sortBy={sortBy}
          sortDir={sortDir}
          onSortChange={(by, dir) => {
            setSortBy(by)
            setSortDir(dir)
          }}
          theme={theme}
          onToggleTheme={() => setTheme((t) => (t === 'light' ? 'dark' : 'light'))}
          onScanAll={handleScanAll}
          isScanningAll={isScanningAll}
          onOpenMountModal={() => {
            setDefaultMountPath('')
            setShowMountModal(true)
          }}
          onOpenMirrorModal={() => setShowMirrorModal(true)}
          showFileControls={activeNav.type !== 'health'}
        />

        <div className="flex-1 min-h-0 flex overflow-hidden">
          <main className="flex-1 overflow-y-auto px-6 py-5">
            {activeNav.type === 'health' ? (
              <HealthView
                activities={overview?.activities || []}
                onSelectEntry={(e) => setSelectedEntry(e)}
                onRevealEntry={handleRevealEntry}
              />
            ) : !hasMounts ? (
              /* Educational & Safe Onboarding Empty State */
              <div className="h-full flex items-center justify-center">
                <div className="max-w-xl w-full p-8 rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-center space-y-5">
                  <div className="w-14 h-14 mx-auto rounded-2xl bg-[var(--accent-soft)] text-[var(--accent)] flex items-center justify-center">
                    <Layers className="w-7 h-7" />
                  </div>
                  <div className="space-y-2">
                    <h2 className="font-display text-[24px] font-semibold text-[var(--ink-primary)]">
                      欢迎来到 拾序 · Findex
                    </h2>
                    <p className="text-[13.5px] text-[var(--ink-secondary)] leading-relaxed">
                      用零侵入的方式理顺本地文件夹：原文件留在原地纹丝不动，代码与剪辑工程自动折叠保护，
                      用虚拟分类、多维标签与智能合集实现毫秒级查找。
                    </p>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-left pt-1">
                    <div className="p-3 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-subtle)]">
                      <ShieldCheck className="w-4 h-4 text-[var(--forest)] mb-1.5" />
                      <div className="text-[12.5px] font-medium">零路径破坏</div>
                      <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                        不移动、不改名，任何外部引用 100% 完好
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-subtle)]">
                      <Sparkles className="w-4 h-4 text-[var(--accent)] mb-1.5" />
                      <div className="text-[12.5px] font-medium">工程自动折叠</div>
                      <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                        识别代码仓与独立软件，整体收纳防刷屏
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-[var(--bg-canvas)] border border-[var(--border-subtle)]">
                      <FolderPlus className="w-4 h-4 text-[var(--cobalt)] mb-1.5" />
                      <div className="text-[12.5px] font-medium">无损镜像导出</div>
                      <div className="text-[11px] text-[var(--ink-muted)] mt-0.5">
                        一键生成快捷方式/硬链接分类目录
                      </div>
                    </div>
                  </div>

                  <div className="pt-2 flex flex-wrap items-center justify-center gap-2.5">
                    <button
                      onClick={() => {
                        setDefaultMountPath('')
                        setShowMountModal(true)
                      }}
                      className="h-10 px-5 rounded-xl bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[13.5px] font-medium inline-flex items-center gap-2 transition-colors cursor-pointer"
                    >
                      <FolderPlus className="w-4 h-4" />
                      <span>挂载第一个本地目录</span>
                    </button>
                  </div>
                </div>
              </div>
            ) : loadingEntries && entries.length === 0 ? (
              <div className="py-20 text-center text-[13px] text-[var(--ink-muted)]">
                正在检索索引档案...
              </div>
            ) : entries.length === 0 ? (
              <div className="py-24 text-center space-y-2">
                <div className="text-[15px] font-medium text-[var(--ink-secondary)]">
                  当前筛选条件下暂无匹配条目
                </div>
                <div className="text-[12.5px] text-[var(--ink-muted)]">
                  试试清空搜索关键词，或切换到「全部纳管档案」看看
                </div>
              </div>
            ) : viewMode === 'grid' ? (
              <FileGrid
                entries={entries}
                selectedId={selectedEntry?.id ?? null}
                onSelect={(e) => {
                  ;(document.activeElement as HTMLElement | null)?.blur?.()
                  setSelectedEntry(e)
                }}
                onQuickLook={openQuickLook}
                onToggleStar={handleToggleStar}
                onReveal={handleRevealEntry}
              />
            ) : (
              <FileList
                entries={entries}
                selectedId={selectedEntry?.id ?? null}
                onSelect={(e) => {
                  ;(document.activeElement as HTMLElement | null)?.blur?.()
                  setSelectedEntry(e)
                }}
                onQuickLook={openQuickLook}
                onToggleStar={handleToggleStar}
                onOpen={handleOpenEntry}
                onReveal={handleRevealEntry}
              />
            )}
          </main>

          {selectedEntry && (
            <DetailDrawer
              entry={selectedEntry}
              allTags={overview?.tags || []}
              onClose={() => setSelectedEntry(null)}
              onEntryUpdated={(updated) => {
                setSelectedEntry(updated)
                if (quickLookEntry?.id === updated.id) setQuickLookEntry(updated)
                setEntries((prev) => prev.map((e) => (e.id === updated.id ? updated : e)))
                fetchOverview()
              }}
              onTagsChanged={fetchOverview}
              onOpen={handleOpenEntry}
              onReveal={handleRevealEntry}
              onQuickLook={openQuickLook}
              onNotify={notify}
            />
          )}
        </div>
      </div>

      {/* QuickLook (Space) Preview Modal */}
      {quickLookEntry && (
        <QuickLookModal
          entry={quickLookEntry}
          index={Math.max(0, entries.findIndex((e) => e.id === quickLookEntry.id))}
          total={entries.length}
          onClose={() => setQuickLookEntry(null)}
          onPrev={() => stepEntry(-1, true)}
          onNext={() => stepEntry(1, true)}
          onToggleStar={handleToggleStar}
          onOpen={handleOpenEntry}
          onReveal={handleRevealEntry}
        />
      )}

      {/* Modals */}
      {showMountModal && (
        <MountModal
          defaultPath={defaultMountPath}
          onClose={() => setShowMountModal(false)}
          onCreated={async () => {
            notify('目录已挂载并完成首次零侵入扫描')
            await refreshAll()
          }}
        />
      )}

      {showCollectionModal && (
        <CollectionModal
          onClose={() => setShowCollectionModal(false)}
          onCreated={async () => {
            notify('新智能合集已创建')
            await fetchOverview()
          }}
        />
      )}

      {showMirrorModal && (
        <MirrorModal
          activeNav={activeNav}
          onClose={() => setShowMirrorModal(false)}
          onExported={() => {
            notify('无损镜像目录导出成功')
            fetchOverview()
          }}
        />
      )}

      {/* Subtle Bottom Toast */}
      {toast && (
        <div className="fixed bottom-5 left-1/2 -translate-x-1/2 z-50 px-4 py-2 rounded-full bg-[var(--ink-primary)] text-[var(--bg-surface)] text-[12.5px] font-medium shadow-lg animate-modal pointer-events-none">
          {toast}
        </div>
      )}
    </div>
  )
}
