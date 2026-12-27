import { lazy, Suspense, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent } from 'react'
import { FolderOpen, FolderPlus, LoaderCircle, SearchX, ShieldCheck, Sparkles, Star, Undo2, X } from 'lucide-react'
import { api, entryScope, request, type BatchReceipt } from './api'
import { useEntries } from './useEntries'
import { useMultiSelect } from './hooks/useMultiSelect'
import { useAgentEvents } from './hooks/useAgentEvents'
import type { AgentProposal } from './components/agentTypes'
import { BatchActionBar, type BatchTagMode } from './components/BatchActionBar'
import { CollectionModal } from './components/CollectionModal'
import { DetailDrawer } from './components/DetailDrawer'
import { DiscoveryModal } from './components/DiscoveryModal'
import type { IntakeRequest, ScanJobStatus } from './components/discoveryTypes'
import { ActiveFilters, EntryFilterDialog, type EntryFilters } from './components/EntryFilters'
import { FileGrid } from './components/FileGrid'
import { FileList } from './components/FileList'
import { HealthView } from './components/HealthView'
import { MountModal } from './components/MountModal'
import { formatSyncModeLabel, type SyncMode } from './components/MountSyncModeControl'
import { QuickLookModal } from './components/QuickLookModal'
import { ScanJobBanner } from './components/ScanJobBanner'
import { Sidebar } from './components/Sidebar'
import { TopBar } from './components/TopBar'
import { scopeLabel, type Saved, type SearchState } from './components/searchState'
import type { TagUndo } from './components/TagLibrary'
import type { EntryItem, NavSection, OverviewData, SmartCollection } from './types'
import { CATEGORY_STYLE, formatBytes } from './utils'

const AgentWorkbenchModal = lazy(() => import('./components/AgentWorkbenchModal').then(m => ({ default: m.AgentWorkbenchModal })))
const AutoTagRulesModal = lazy(() => import('./components/AutoTagRulesModal'))
const TagLibrary = lazy(() => import('./components/TagLibrary').then(m => ({default:m.TagLibrary})))
const InventoryModal = lazy(() => import('./components/InventoryModal').then(m => ({default:m.InventoryModal})))
const SpaceReport = lazy(() => import('./components/SpaceReport').then(m => ({default:m.SpaceReport})))
const FolderBrowser = lazy(() => import('./components/FolderBrowser'))
const VersionFamiliesView = lazy(() => import('./components/VersionFamiliesView'))
const CommandPalette = lazy(() => import('./components/CommandPalette'))
const MirrorModal = lazy(() => import('./components/MirrorModal').then(m => ({default: m.MirrorModal})))
const TransferModal = lazy(() => import('./components/TransferModal').then(m => ({default:m.TransferModal})))
const MissingModal = lazy(() => import('./components/MissingModal').then(m => ({default:m.MissingModal})))
const AssistantModal = lazy(() => import('./components/AssistantModal').then(m => ({ default: m.AssistantModal })))
const SearchTools = lazy(() => import('./components/SearchTools').then(m => ({default:m.SearchTools})))
const NoteDialog = lazy(() => import('./components/SearchTools').then(m => ({default:m.NoteDialog})))
type MatchRow = {id:number; name:string; path:string; starred:number}

// Save cosmetic preferences only. Paths, selections and search terms stay in memory.
function usePreference<T extends string>(key: string, allowed: readonly T[], fallback: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const saved = localStorage.getItem(key)
      return allowed.find((item) => item === saved) ?? fallback
    } catch {
      return fallback
    }
  })
  useEffect(() => {
    try {
      localStorage.setItem(key, value)
    } catch {
      // Browsing with storage blocked should still work for the current session.
    }
  }, [key, value])
  return [value, setValue] as const
}

const NAV_BREAKPOINT = '(max-width: 899px)'

export default function App() {
  const [theme, setTheme] = usePreference('findex-theme', ['light', 'dark'], 'light')
  const [desktopNav, setDesktopNav] = usePreference('findex-sidebar', ['open', 'closed'], 'open')
  const [narrow, setNarrow] = useState(() => window.matchMedia(NAV_BREAKPOINT).matches)
  const [mobileNav, setMobileNav] = useState(false)
  const sidebarOpen = narrow ? mobileNav : desktopNav === 'open'
  const toggleNav = useCallback(() => {
    if (narrow) setMobileNav((open) => !open)
    else setDesktopNav((state) => state === 'open' ? 'closed' : 'open')
  }, [narrow, setDesktopNav])

  useEffect(() => {
    const media = window.matchMedia(NAV_BREAKPOINT)
    const update = () => {
      setMobileNav(false)
      setNarrow(media.matches)
    }
    update()
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  const [overview, setOverview] = useState<OverviewData | null>(null)
  const [activeNav, setActiveNav] = useState<NavSection>({ type: 'all' })
  const [overviewError, setOverviewError] = useState('')
  const overviewRequest = useRef<AbortController | null>(null)
  const listContainer = useRef<HTMLElement>(null)

  const [search, setSearch] = useState('')
  const [filters, setFilters] = useState<EntryFilters>({})
  const [showFilters, setShowFilters] = useState(false)
  const [toolsTab,setToolsTab] = useState<'find'|'saved'|'index'|null>(null)
  const [saved,setSaved] = useState<Saved[]>([])
  const [showTags,setShowTags] = useState(false)
  const [transfer,setTransfer]=useState<{mid?:number}|null>(null)
  const [missing,setMissing]=useState<{mid?:number}|null>(null)
  const [showRules, setShowRules] = useState(false)
  const [commands, setCommands] = useState(false)
  const [jumpId, setJumpId] = useState<number | null>(null)
  const [tagUndo,setTagUndo] = useState<TagUndo|null>(null)
  const [inventory,setInventory] = useState<{state:SearchState;total:number;selected:number[];label:string}|null>(null)
  const [noteIds,setNoteIds] = useState<number[]|null>(null)
  const [crossPage,setCrossPage] = useState<MatchRow[]|null>(null)
  const [selecting,setSelecting] = useState(false)
  const selectionRequest = useRef<AbortController | null>(null)
  const filtered = Object.keys(filters).length > 0
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [viewMode, setViewMode] = usePreference('findex-view', ['grid', 'list'], 'grid')
  const [sortBy, setSortBy] = usePreference('findex-sort', ['mtime', 'size', 'name'], 'mtime')
  const [sortDir, setSortDir] = usePreference('findex-order', ['asc', 'desc'], 'desc')

  const [selectedEntry, setSelectedEntry] = useState<EntryItem | null>(null)
  const [quickLookEntry, setQuickLookEntry] = useState<EntryItem | null>(null)
  const [showMountModal, setShowMountModal] = useState(false)
  const [showDiscoveryModal, setShowDiscoveryModal] = useState(false)
  const [showAgent, setShowAgent] = useState(false)
  const [aiIds, setAiIds] = useState<number[] | null>(null)
  const [scanJob, setScanJob] = useState<ScanJobStatus | null>(null)
  const [cancellingJob, setCancellingJob] = useState(false)
  const dismissedJobId = useRef<string | null>(null)
  const lastJobProgress = useRef<{ id: string; completed: number; status: string } | null>(null)
  const [collectionEditor, setCollectionEditor] = useState<{
    source?: SmartCollection
    duplicate?: boolean
  } | null>(null)
  const [showMirrorModal, setShowMirrorModal] = useState(false)
  const [mirrorEntryIds, setMirrorEntryIds] = useState<number[] | undefined>(undefined)
  const [scanningMountId, setScanningMountId] = useState<number | null>(null)
  const [isScanningAll, setIsScanningAll] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const [undo, setUndo] = useState<{ token: string; message: string; expires: number } | null>(null)
  const [undoing, setUndoing] = useState(false)
  const [undoneToken, setUndoneToken] = useState<string>()

  useLayoutEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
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
    overviewRequest.current?.abort()
    const controller = new AbortController()
    overviewRequest.current = controller
    try {
      const data = await api.getOverview(controller.signal)
      if (controller.signal.aborted) return
      setOverview(data)
      setActiveNav(nav => {
        if (nav.type === 'collection' && !data.collections.some(c => c.id === nav.collectionId)) return { type: 'all' }
        return nav
      })
      setOverviewError('')
    } catch (err) {
      if (!controller.signal.aborted) {
        setOverviewError(err instanceof Error ? err.message : '无法连接本地索引服务')
      }
    }
  }, [])

  useEffect(() => {
    fetchOverview()
    const poll = () => {
      if (!document.hidden) fetchOverview()
    }
    const timer = setInterval(poll, 15000)
    document.addEventListener('visibilitychange', poll)
    return () => {
      overviewRequest.current?.abort()
      clearInterval(timer)
      document.removeEventListener('visibilitychange', poll)
    }
  }, [fetchOverview])

  // A scan may replace a file without changing the total count.
  const indexVersion = overview
    ? JSON.stringify(overview.mounts.map((m) => [m.id, m.enabled, m.last_scan_attempt_at, m.last_scanned_at]))
    : null
  const activeCollection = activeNav.type === 'collection'
    ? overview?.collections.find((col) => col.id === activeNav.collectionId)
    : undefined
  const { entries, totalEntries, listError, loadingEntries, refresh, loadMore, queryKey, revision: entryRevision } =
    useEntries(activeNav, debouncedSearch, filters, sortBy, sortDir, indexVersion, activeCollection?.rules)
  const health = activeNav.type === 'health' || activeNav.type === 'space' || activeNav.type === 'versions'

  const orderedIds = useMemo(() => entries.map((e) => e.id), [entries])
  const multiSelect = useMultiSelect(orderedIds, {pruneOnChange:!crossPage})
  useEffect(()=>{
    const controller = new AbortController()
    request<Saved[]>('/api/search/saved',{signal:controller.signal}).then(setSaved).catch(()=>{})
    return ()=>controller.abort()
  },[])
  function applySearch(s:SearchState) {
    setSearch(s.search);setDebouncedSearch(s.search);setFilters(s.filters);setActiveNav(s.nav)
    setSortBy(s.sortBy);setSortDir(s.sortDir);setToolsTab(null);setMobileNav(false);refresh()
  }
  const selectionRows = useMemo(()=>{
    if (!crossPage) return entries
    const visible = new Set(orderedIds)
    return [...entries,...crossPage.filter(row=>!visible.has(row.id))]
  },[entries,crossPage,orderedIds])
  useEffect(()=>{
    if (!multiSelect.selectedCount) {
      selectionRequest.current?.abort()
      setSelecting(false)
      setCrossPage(null)
    }
  },[multiSelect.selectedCount])
  useLayoutEffect(()=>{
    setCrossPage(null)
    setSelecting(false)
    return ()=>selectionRequest.current?.abort()
  },[queryKey,indexVersion])

  async function selectMatches(){
    selectionRequest.current?.abort()
    const controller = new AbortController()
    selectionRequest.current=controller
    setSelecting(true)
    try {
      const result = await request<{items:MatchRow[];total:number}>('/api/entries/selection',{
        method:'POST', signal:controller.signal,
        body:JSON.stringify({...entryScope(activeNav,debouncedSearch,filters),sort_by:sortBy,sort_dir:sortDir})
      })
      if (controller.signal.aborted) return
      if (result.total!==totalEntries || entries.some((row,i)=>row.id!==result.items[i]?.id)) {
        refresh(); notify('匹配结果已变化，请刷新后重新选择'); return
      }
      setCrossPage(result.items)
      multiSelect.setSelectedIds(new Set(result.items.map(row=>row.id)))
    } catch(e) {
      if (!controller.signal.aborted) notify(e instanceof Error ? e.message : '选择失败')
    } finally {
      if (!controller.signal.aborted) setSelecting(false)
    }
  }

  const selectedEntriesSummary = useMemo(() => {
    if (multiSelect.selectedCount === 0) {
      return { allStarred: false, someStarred: false }
    }
    let starredCount = 0
    let matchedCount = 0
    for (const e of selectionRows) {
      if (multiSelect.selectedIds.has(e.id)) {
        matchedCount += 1
        if (e.starred) starredCount += 1
      }
    }
    return {
      allStarred: matchedCount > 0 && starredCount === matchedCount,
      someStarred: starredCount > 0,
    }
  }, [selectionRows, multiSelect.selectedCount, multiSelect.selectedIds])

  useEffect(() => {
    if (listContainer.current) listContainer.current.scrollTop = 0
    setSelectedEntry(null)
    setQuickLookEntry(null)
    multiSelect.clearSelection()
  }, [queryKey, health, multiSelect.clearSelection])

  useEffect(() => {
    if (health || loadingEntries || listError) return
    const reconcile = (current: EntryItem | null) =>
      current ? entries.find((e) => e.id === current.id) ?? null : null
    setSelectedEntry(reconcile)
    setQuickLookEntry(reconcile)
  }, [entries, health, loadingEntries, listError])

  const [reportRefresh, setReportRefresh] = useState(0)
  const refreshEntries = useCallback(() => {
    refresh()
    if (health) setReportRefresh(value => value + 1)
  }, [refresh, health])
  const refreshAll = useCallback(() => {
    refreshEntries()
    return fetchOverview()
  }, [fetchOverview, refreshEntries])

  // Keep the first deadline so a continuous stream cannot postpone refreshes.
  const agentRefresh = useRef({ timer: undefined as number | undefined, entries: false, overview: false })
  useEffect(() => () => window.clearTimeout(agentRefresh.current.timer), [])
  function queueAgentRefresh(entries: boolean, overview: boolean) {
    if (!entries && !overview) return
    const pending = agentRefresh.current
    pending.entries ||= entries
    pending.overview ||= overview
    if (pending.timer !== undefined) return
    pending.timer = window.setTimeout(() => {
      pending.timer = undefined
      if (pending.entries) refreshEntries()
      if (pending.overview) void fetchOverview()
      pending.entries = pending.overview = false
    }, 150)
  }

  const localDecision = useRef<Pick<AgentProposal, 'id' | 'status'> | null>(null)
  const { connection, revision, pendingProposals } = useAgentEvents(overview?.agent_summary, (event) => {
    queueAgentRefresh(event.refresh_entries === true, event.refresh_overview === true)
    // A delayed broadcast must not replace the more detailed local result toast.
    const decision = localDecision.current
    const local = decision && event.proposal_id === decision.id && event.event_type === 'agent_proposal_' + decision.status
    if (event.message && !local) notify(event.message)
    if (event.undo_token) {
      const token = event.undo_token
      const expires = Date.now() + (event.undo_seconds ?? 60) * 1000
      setUndo(current => current?.token === token ? current : {
        token,
        message: event.message,
        expires,
      })
    } else if (event.event_type === 'agent_undo' || event.event_type === 'batch_undo' || event.event_type.startsWith('agent_batch_')) {
      setUndo(null)
    }
  }, () => queueAgentRefresh(true, true))

  // Health selections come from a report, outside the paginated entry list.
  const reportEntryId = health ? selectedEntry?.id : undefined
  useEffect(() => {
    if (reportEntryId === undefined) return
    let live = true
    api.getEntry(reportEntryId).then((entry) => {
      if (!live) return
      const reconcile = (current: EntryItem | null) => current?.id === entry.id ? entry : current
      setSelectedEntry(reconcile)
      setQuickLookEntry(reconcile)
    }).catch(() => {})
    return () => { live = false }
  }, [reportEntryId, reportRefresh])

  useEffect(() => {
    let active = true
    api
      .getCurrentScanJob()
      .then(({ job }) => {
        if (!active || !job) return
        if (job.status === 'running') {
          dismissedJobId.current = null
          lastJobProgress.current = { id: job.job_id, completed: job.completed_mounts, status: job.status }
          setScanJob(job)
        }
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    if (!scanJob || scanJob.status !== 'running') return
    let active = true
    const pollJob = async () => {
      try {
        const { job } = await api.getCurrentScanJob()
        if (!active) return
        if (!job) {
          setScanJob(null)
          return
        }
        const prev = lastJobProgress.current
        const progressed =
          !prev ||
          prev.id !== job.job_id ||
          prev.completed !== job.completed_mounts ||
          prev.status !== job.status
        lastJobProgress.current = { id: job.job_id, completed: job.completed_mounts, status: job.status }
        setScanJob(job)
        if (job.status !== 'running') {
          setCancellingJob(false)
        }
        if (progressed && (job.completed_mounts > 0 || job.status !== 'running')) {
          void refreshAll()
        }
      } catch {
        // Keep polling on transient local hiccups
      }
    }
    const timer = window.setInterval(() => {
      void pollJob()
    }, 600)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [scanJob?.job_id, scanJob?.status, refreshAll])

  const handleStartIntake = useCallback(async (req: IntakeRequest) => {
    const job = await api.startDiscoveryIntake(req)
    dismissedJobId.current = null
    setCancellingJob(false)
    lastJobProgress.current = { id: job.job_id, completed: job.completed_mounts, status: job.status }
    setScanJob(job)
    notify(`已启动后台收纳：${job.total_mounts} 个目录正在建立只读索引`)
    void fetchOverview()
    return job
  }, [fetchOverview, notify])

  const handleCancelScanJob = useCallback(async (jobId: string) => {
    setCancellingJob(true)
    try {
      const updated = await api.cancelScanJob(jobId)
      setScanJob(updated)
      notify('正在取消后台扫描，已完成目录将保留')
    } catch (err) {
      setCancellingJob(false)
      notify(err instanceof Error ? err.message : '取消扫描失败')
    }
  }, [notify])

  const handleScanMount = async (mountId: number) => {
    setScanningMountId(mountId)
    try {
      const res = await api.scanMount(mountId)
      notify(res.error || res.partial
        ? `同步未完成：${res.error || '请查看目录状态'}`
        : `同步完成：${res.scanned_files} 文件，${res.folded_projects} 折叠工程 (${res.duration_ms}ms)`)
      await fetchOverview()
    } catch (err) {
      notify(err instanceof Error ? err.message : '扫描失败')
      await fetchOverview()
    } finally {
      setScanningMountId(null)
    }
  }

  const handleScanAll = async () => {
    setIsScanningAll(true)
    try {
      const { results } = await api.scanAll()
      const failed = results.filter((r) => r.error || ('partial' in r && r.partial))
      if (failed.length) {
        const first = failed[0]
        const name = overview?.mounts.find((m) => m.id === first.mount_id)?.name || '目录'
        notify(`${failed.length}/${results.length} 个目录同步未完成。${name}：${first.error || '请重试'}`)
      } else {
        notify(results.length ? `已同步 ${results.length} 个目录` : '暂无启用的挂载目录')
      }
      await fetchOverview()
    } catch (err) {
      notify(err instanceof Error ? err.message : '同步失败')
    } finally {
      setIsScanningAll(false)
    }
  }

  const handleUpdateMountSync = async (mountId: number, mode: SyncMode, intervalMinutes: number) => {
    try {
      const updated = await api.updateMount(mountId, {
        sync_mode: mode,
        sync_interval_minutes: intervalMinutes,
      })
      setOverview((current) => current && {
        ...current,
        mounts: current.mounts.map((m) => (m.id === mountId ? updated : m)),
      })
      notify(`「${updated.name}」已切换为${formatSyncModeLabel(mode, intervalMinutes)}`)
      void fetchOverview()
    } catch (err) {
      notify(err instanceof Error ? err.message : '更新同步方式失败')
    }
  }

  const handleDeleteMount = async (mountId: number, name: string) => {
    if (!confirm(`确定移除挂载「${name}」吗？\n会清除此目录的索引、星标、标签关联和备注（含失联条目），无法撤销。原文件不受影响。`)) {
      return
    }
    try {
      await api.deleteMount(mountId)
      setActiveNav((nav) => nav.type === 'mount' && nav.mountId === mountId ? { type: 'all' } : nav)
      setSelectedEntry((e) => e?.mount_id === mountId ? null : e)
      notify(`已移除挂载「${name}」`)
      await fetchOverview()
    } catch (err) {
      notify(err instanceof Error ? err.message : '移除挂载失败')
    }
  }

  const handleDeleteCollection = async (collectionId: number, name: string) => {
    if (!confirm(`确定删除智能合集「${name}」吗？原文件不受任何影响。`)) return
    try {
      await api.deleteCollection(collectionId)
      setActiveNav((nav) =>
        nav.type === 'collection' && nav.collectionId === collectionId ? { type: 'all' } : nav)
      notify(`已删除智能合集「${name}」`)
      await fetchOverview()
    } catch (err) {
      notify(err instanceof Error ? err.message : '删除智能合集失败')
    }
  }

  // A delayed blur/save for A must not reopen A after the user chose B.
  const handleEntryUpdated = (updated: EntryItem) => {
    const replace = (current: EntryItem | null) => current?.id === updated.id ? updated : current
    setSelectedEntry(replace)
    setQuickLookEntry(replace)
    refreshAll()
  }

  const handleToggleStar = async (entry: EntryItem) => {
    try {
      handleEntryUpdated(await api.updateEntry(entry.id, { starred: !entry.starred }))
    } catch (err) {
      notify(err instanceof Error ? err.message : '更新星标失败')
    }
  }

  const copyPaths = useCallback(async () => {
    const paths = selectionRows.filter((entry) => multiSelect.selectedIds.has(entry.id))
    if (!paths.length) return
    try {
      await navigator.clipboard.writeText(paths.map((entry) => `"${entry.path}"`).join('\r\n'))
      notify(`已复制 ${paths.length} 条完整路径`)
    } catch {
      notify('无法复制路径，请检查浏览器的剪贴板权限')
    }
  }, [selectionRows, multiSelect.selectedIds, notify])

  const handleItemClick = useCallback(
    (entry: EntryItem, e: MouseEvent) => {
      if (multiSelect.handleItemClick(entry.id, e)) return
      multiSelect.setLastAnchorId(entry.id)
      setSelectedEntry(entry)
    },
    [multiSelect],
  )

  const showReceipt = useCallback((label: string, count: number, result: BatchReceipt) => {
    const skipped = count - result.updated
    const message = `${label} · ${result.changed} 项已更改${skipped ? `，跳过 ${skipped} 项` : ''}`
    if (!result.undo_token) {
      setUndo(null)
      notify(message)
      return
    }
    const token = result.undo_token
    const expires = Date.now() + result.undo_seconds * 1000
    setUndo(current => ({ token, message, expires: current?.token === token ? current.expires : expires }))
  }, [notify])

  useEffect(() => {
    if (!undo) return
    const timer = window.setTimeout(() => setUndo(null), Math.max(0, undo.expires - Date.now()))
    return () => window.clearTimeout(timer)
  }, [undo])

  const undoBatch = useCallback(async (token = undo?.token) => {
    if (!token || undoing) return false
    setUndoing(true)
    try {
      const { restored, skipped } = await api.undoBatch(token)
      setUndoneToken(token)
      notify(`已恢复 ${restored} 项${skipped ? `，跳过 ${skipped} 项已变更或失联的记录` : ''}`)
      void refreshAll()
      return true
    } catch (err) {
      notify(err instanceof Error ? err.message : '撤销失败，记录可能已过期或失效')
      return false
    } finally {
      setUndo((current) => current?.token === token ? null : current)
      setUndoing(false)
    }
  }, [undo, undoing, notify, refreshAll])

  const handleBatchStar = useCallback(
    async (ids: number[], starred: boolean) => {
      const idSet = new Set(ids)
      const res = await api.batchStar(ids, starred)
      if (crossPage) multiSelect.clearSelection()
      showReceipt(starred ? '批量收藏' : '批量取消收藏', ids.length, res)
      setSelectedEntry((prev) => (prev && idSet.has(prev.id) ? { ...prev, starred } : prev))
      setQuickLookEntry((prev) => (prev && idSet.has(prev.id) ? { ...prev, starred } : prev))
      await refreshAll()
    },
    [showReceipt, refreshAll, crossPage, multiSelect.clearSelection],
  )

  const handleBatchTags = useCallback(
    async (ids: number[], tagIds: number[], mode: BatchTagMode) => {
      const res = await api.batchTags(ids, tagIds, mode)
      if (crossPage) multiSelect.clearSelection()
      const label = mode === 'add' ? '批量追加标签' : mode === 'remove' ? '批量移除标签' : '批量覆盖标签'
      showReceipt(label, ids.length, res)
      await refreshAll()
    },
    [showReceipt, refreshAll, crossPage, multiSelect.clearSelection],
  )

  const handleCreateTagInline = useCallback(
    async (name: string, color: string) => {
      const created = await api.createTag(name, color)
      await fetchOverview()
      return created
    },
    [fetchOverview],
  )

  const openQuickLook = useCallback((entry: EntryItem) => {
    setSelectedEntry(entry)
    setQuickLookEntry(entry)
  }, [])

  const stepEntry = useCallback((delta: number, syncQuickLook: boolean) => {
    if (!entries.length) return
    const anchor = quickLookEntry ?? selectedEntry
    const index = entries.findIndex((entry) => entry.id === anchor?.id)
    const next = index < 0
      ? delta > 0 ? 0 : entries.length - 1
      : (index + delta + entries.length) % entries.length
    setSelectedEntry(entries[next])
    if (syncQuickLook) setQuickLookEntry(entries[next])
  }, [entries, quickLookEntry, selectedEntry])

  // Wait for the global search page before selecting an entry outside the previous scope.
  useEffect(() => {
    if (jumpId === null || loadingEntries) return
    const entry = entries.find(e => e.id === jumpId)
    setJumpId(null)
    if (entry) openQuickLook(entry)
    else notify(listError || '索引已变化，请重新搜索该档案')
  }, [jumpId, entries, loadingEntries, listError, openQuickLook, notify])

  const workbench = !missing && !transfer && !showRules && !showTags && !inventory && !toolsTab && !noteIds && !aiIds && !showAgent && !showFilters && !showMountModal && !showDiscoveryModal && !collectionEditor && !showMirrorModal
  const shortcutsEnabled = workbench && !commands && !quickLookEntry && !mobileNav
  useEffect(() => {
    const toggle = (e: KeyboardEvent) => {
      if (e.isComposing || e.altKey || e.shiftKey || !(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== 'k') return
      e.preventDefault()
      if (e.repeat || !workbench || document.querySelector('.fx-diff[open], .fx-form[open]')) return
      setMobileNav(false)
      setCommands(value => !value)
    }
    window.addEventListener('keydown', toggle)
    return () => window.removeEventListener('keydown', toggle)
  }, [workbench])
  useEffect(() => {
    if (!shortcutsEnabled) return
    const keydown = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing || e.altKey) return
      const target = e.target instanceof HTMLElement ? e.target : null
      // Each file button and dialog handles its own keys first. Never intercept
      // spaces, arrows or IME escape from media controls and editable fields.
      if (target?.closest('dialog, [role="dialog"], input, select, textarea, video, audio') || target?.isContentEditable) return
      if (multiSelect.isMultiSelectMode && (e.ctrlKey || e.metaKey) && !e.shiftKey &&
          e.key.toLowerCase() === 'c' && !window.getSelection()?.toString()) {
        e.preventDefault()
        void copyPaths()
        return
      }
      if (undo && (e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'z') {
        e.preventDefault()
        void undoBatch()
        return
      }
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'a') {
        if (!health && entries.length > 0) {
          e.preventDefault()
          multiSelect.selectAll()
        }
        return
      }
      if (e.metaKey || e.ctrlKey || e.shiftKey) return
      if (e.key === 'Escape') {
        if (multiSelect.isMultiSelectMode) {
          e.preventDefault()
          multiSelect.clearSelection()
          return
        }
        if (selectedEntry) {
          e.preventDefault()
          setSelectedEntry(null)
          return
        }
      }
      if (health || !entries.length || target?.closest('button, a, [role="button"]')) return
      if (e.code === 'Space' && !e.repeat) {
        e.preventDefault()
        openQuickLook(selectedEntry ?? entries[0])
      } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
        e.preventDefault()
        stepEntry(e.key === 'ArrowLeft' ? -1 : 1, false)
      }
    }
    window.addEventListener('keydown', keydown)
    return () => window.removeEventListener('keydown', keydown)
  }, [shortcutsEnabled, health, entries, selectedEntry, multiSelect, openQuickLook, stepEntry, undo, undoBatch, copyPaths])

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

  const searching = filtered || Boolean(debouncedSearch.trim())
  const busy = search.trim() !== debouncedSearch.trim() || loadingEntries
  const headerMeta = useMemo(() => {
    if (activeNav.type === 'space') return { title: '空间分析', subtitle: '按索引中的逻辑大小统计，点击查看对应档案' }
    if (activeNav.type === 'versions') return { title: '版本家族', subtitle: '按文件名和扩展名归组，推荐顺序以修改时间为准' }
    if (activeNav.type === 'health') return { title: '无损体检', subtitle: '重复文件、空间占用和受保护工程' }

    let title = '全部档案'
    let context = ''
    if (activeNav.type === 'starred') title = '星标收藏'
    if (activeNav.type === 'category') title = (CATEGORY_STYLE[activeNav.category] || CATEGORY_STYLE.other).label
    if (activeNav.type === 'collection') {
      title = activeCollection?.name || '智能合集'
      context = activeCollection?.description || ''
    }
    if (activeNav.type === 'tag') {
      const tag = overview?.tags.find((t) => t.id === activeNav.tagId)
      title = '# ' + (tag?.name || '标签')
    }
    if (activeNav.type === 'mount') {
      const m = overview?.mounts.find((x) => x.id === activeNav.mountId)
      title = m?.name || '挂载目录'
      context = m?.path || ''
    }
    if (activeNav.type === 'all' && overview) context = formatBytes(overview.stats.total_size)
    const count = totalEntries.toLocaleString() + ' 项'
    const subtitle = busy && !totalEntries ? '检索中…'
      : listError && !totalEntries ? '无法加载'
      : searching ? '找到 ' + count
      : context ? count + ' · ' + context : count
    return { title, subtitle }
  }, [activeNav, activeCollection, overview, totalEntries, searching, busy, listError])

  const addMount = () => {
    setMobileNav(false)
    setShowMountModal(true)
  }
  const openDiscovery = () => {
    setMobileNav(false)
    setShowDiscoveryModal(true)
  }
  const scanning = isScanningAll || scanningMountId !== null
  const hasMounts = (overview?.mounts?.length ?? 0) > 0
  const exportLabel = activeNav.type === 'mount' && overview
    ? scopeLabel(activeNav, overview) ?? headerMeta.title : headerMeta.title
  const directOnly = activeNav.type === 'mount' && activeNav.folderRecursive === false
  const scanWarnings = overview?.mounts.flatMap((mount) => {
    const watcherError = overview.watcher.errors?.[mount.id]
    const reason = [mount.scan_error, watcherError].filter(Boolean).join('；')
    return mount.enabled && reason ? [`${mount.name}：${reason}`] : []
  }) ?? []

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[var(--bg-canvas)] text-[var(--ink-primary)]">
      {sidebarOpen && (
        <Sidebar
          onMissing={mid=>{setMobileNav(false);setMissing({mid})}}
          onTransfer={mid=>{setMobileNav(false);setTransfer({mid})}}
          onAutoRules={() => { setMobileNav(false); setShowRules(true) }}
          onManageTags={()=>{setMobileNav(false);setShowTags(true)}}
          saved={saved}
          onApplySearch={applySearch}
          onManageSearch={()=>{setMobileNav(false);setToolsTab('saved')}}
          key={narrow ? 'mobile' : 'desktop'}
          overview={overview}
          activeNav={activeNav}
          onDismiss={narrow ? () => setMobileNav(false) : undefined}
          onSelectNav={(nav) => {
            setMobileNav(false)
            setActiveNav(nav)
            if (nav.type === 'health' || nav.type === 'space' || nav.type === 'versions') setSelectedEntry(null)
          }}
          onOpenMountModal={addMount}
          onOpenDiscoveryModal={openDiscovery}
          onOpenCollectionModal={(source, duplicate) => {
            setMobileNav(false)
            setCollectionEditor({ source, duplicate })
          }}
          onScanMount={handleScanMount}
          onUpdateMountSync={handleUpdateMountSync}
          onDeleteMount={handleDeleteMount}
          onDeleteCollection={handleDeleteCollection}
          scanningMountId={scanningMountId}
          isScanningAll={isScanningAll}
        />
      )}

      <div className="flex h-full min-w-0 flex-1 flex-col">
        <TopBar
          onCommands={() => setCommands(true)}
          title={headerMeta.title}
          subtitle={headerMeta.subtitle}
          search={search}
          onSearchChange={setSearch}
          onOpenSearchTools={()=>setToolsTab('find')}
          onInventory={()=>{
            if (!totalEntries) {notify('当前没有可导出的文件');return}
            setInventory({state:{nav:activeNav,search:debouncedSearch,filters,sortBy,sortDir},total:totalEntries,
              selected:multiSelect.selectedList,label:exportLabel})
          }}
          filtered={filtered}
          onOpenFilters={() => setShowFilters(true)}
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
          scanning={scanning}
          onOpenMountModal={addMount}
          onOpenAgent={() => setShowAgent(true)}
          onOpenAI={() => setAiIds(multiSelect.selectedCount ? multiSelect.selectedList : selectedEntry ? [selectedEntry.id] : [])}
          agentConnection={connection}
          pendingProposals={pendingProposals}
          onOpenMirrorModal={() => {
            setMirrorEntryIds(undefined)
            setShowMirrorModal(true)
          }}
          health={health}
          hasMounts={hasMounts}
          narrow={narrow}
          sidebarOpen={sidebarOpen}
          onToggleSidebar={toggleNav}
          shortcutsEnabled={shortcutsEnabled}
          busy={busy}
        />

        {hasMounts && !health && filtered && <ActiveFilters value={filters} onChange={setFilters} />}

        {scanJob && dismissedJobId.current !== scanJob.job_id && (
          <ScanJobBanner
            job={scanJob}
            cancelling={cancellingJob}
            onCancel={(jobId) => { void handleCancelScanJob(jobId) }}
            onDismiss={() => {
              dismissedJobId.current = scanJob.job_id
              setScanJob(null)
            }}
          />
        )}

        {undo && (
          <div className="flex items-center gap-2 border-b border-[var(--border-subtle)] bg-[var(--forest-soft)] px-[var(--gutter)] py-1.5 text-[12.5px] text-[var(--forest)]">
            <span role="status" className="min-w-0 flex-1">{undo.message}</span>
            <UndoCountdown key={undo.token} expires={undo.expires} />
            <button type="button" onClick={() => void undoBatch()} disabled={undoing} aria-label="撤销" aria-keyshortcuts="Control+Z Meta+Z"
              className="inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-2 font-medium hover:bg-[var(--bg-surface)]">
              <Undo2 size={15} />{undoing ? '撤销中…' : '撤销'}
              <kbd className="hidden text-[11px] opacity-75 sm:inline">Ctrl Z</kbd>
            </button>
            <button type="button" aria-label="关闭撤销提示" onClick={() => setUndo(null)}
              className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg hover:bg-[var(--bg-surface)]">
              <X size={15} />
            </button>
          </div>
        )}
        <div className="flex min-h-0 flex-1 overflow-hidden">
          <main ref={listContainer} aria-label={headerMeta.title}
            className={`min-w-0 flex-1 overflow-y-auto overscroll-contain px-[var(--gutter)] py-[18px] max-sm:py-3 ${
              multiSelect.isMultiSelectMode && !health ? 'pb-24' : ''
            }`}>
            {overviewError && (
              <div role="alert" className="mb-4 break-all rounded-xl bg-[var(--crimson-soft)] p-3 text-[13px] text-[var(--crimson)]">
                索引服务连接失败，当前数据可能过期：{overviewError}
                <button onClick={fetchOverview} className="ml-3 underline cursor-pointer">重新连接</button>
              </div>
            )}
            {scanWarnings.length > 0 && (
              <div role="status" className="mb-4 rounded-xl border border-[var(--border-strong)] p-3 text-[13px] text-[var(--amber)] break-all">
                <strong>部分目录同步异常，索引可能不完整。请检查目录后重新扫描。</strong>
                {scanWarnings.map((warning, i) => <p key={i}>{warning}</p>)}
              </div>
            )}
            {listError && !health && (
              <div role="alert" className="mb-4 break-all text-[13px] text-[var(--crimson)]">
                文件列表加载失败：{listError}
                <button onClick={refresh} className="ml-3 underline cursor-pointer">重试</button>
              </div>
            )}
            {hasMounts && activeNav.type === 'mount' && (
              <Suspense fallback={<div className="h-10" />}>
                <FolderBrowser key={JSON.stringify([activeNav.mountId, activeNav.folder])}
                  nav={activeNav} search={debouncedSearch} filters={filters}
                  revision={entryRevision} onNavigate={setActiveNav} />
              </Suspense>
            )}
            {!overview ? (
              !overviewError && <Loading label="正在连接本地索引" />
            ) : activeNav.type === 'versions' ? (
              <Suspense fallback={<Loading label="正在归组版本档案" />}>
                <VersionFamiliesView data={overview} revision={entryRevision} onMarked={result => {
                  if (result.changed) {
                    showReceipt('标记版本', result.updated, result)
                    void refreshAll()
                  } else notify('所选标记已存在')
                }} />
              </Suspense>
            ) : activeNav.type === 'space' ? (
              <Suspense fallback={<Loading label="正在汇总索引" />}>
                <SpaceReport
                  onMissing={()=>setMissing({})}
                  revision={`${indexVersion ?? ''}:${reportRefresh}`}
                  onApply={applySearch}
                  onMount={addMount}
                />
              </Suspense>
            ) : health ? (
              <HealthView
                indexVersion={indexVersion}
                activities={overview.activities}
                onSelectEntry={setSelectedEntry}
                onRevealEntry={handleRevealEntry}
              />
            ) : !hasMounts ? (
              <Welcome onMount={addMount} onDiscover={openDiscovery} />
            ) : busy && !entries.length ? (
              <Loading label="正在检索档案" />
            ) : listError && !entries.length ? null : !entries.length && directOnly ? (
              <div role="status" className="py-10 text-center text-[13px] text-[var(--ink-secondary)]">
                <p>{searching ? '当前层没有匹配的档案' : '当前层没有直属文件或折叠工程'}</p>
                <button className="shell-button mt-2" onClick={() => setActiveNav({ ...activeNav, folderRecursive: true })}>
                  查看含子目录的结果
                </button>
              </div>
            ) : !entries.length ? (
              <div className="flex min-h-full flex-col items-center justify-center gap-2 py-8 text-center">
                <div className="mb-2 text-[var(--accent)]">
                  {searching ? <SearchX size={32} /> : activeNav.type === 'starred' ? <Star size={32} /> : <FolderOpen size={32} />}
                </div>
                <h2 role="status" className="text-[18px] font-semibold">
                  {searching ? '没有找到匹配的档案' : activeNav.type === 'starred' ? '还没有星标收藏' : '这里暂时没有档案'}
                </h2>
                <p className="text-[13px] text-[var(--ink-secondary)]">
                  {filtered ? '试试放宽筛选条件，或移除部分条件。'
                    : /^正文[:：]/.test(debouncedSearch) ? '请确认该目录已建立正文索引，或尝试更短的关键词。'
                    : searching ? '试试更短的文件名、路径、标签或备注。'
                    : activeNav.type === 'starred' ? '点亮文件旁的星标，就能在这里快速找到它。'
                    : activeNav.type === 'all' || activeNav.type === 'mount'
                      ? '确认文件夹中有可读取的文件，然后重新扫描。' : '没有符合当前条件的内容。'}
                </p>
                <div className="mt-3 flex flex-wrap justify-center gap-2">
                  {searching && <button className="shell-button" onClick={()=>setToolsTab('index')}>管理正文索引</button>}
                  {filtered && <button className="shell-button primary" onClick={() => setShowFilters(true)}>调整筛选</button>}
                  {debouncedSearch.trim() && <button className={filtered ? 'shell-button' : 'shell-button primary'} onClick={() => setSearch('')}>清空关键词</button>}
                  {!searching && activeCollection && (
                    <button className="shell-button primary" onClick={() => setCollectionEditor({ source: activeCollection })}>
                      编辑合集规则
                    </button>
                  )}
                  {activeNav.type !== 'all' && (
                    <button className="shell-button border border-[var(--border-strong)]" onClick={() => setActiveNav({ type: 'all' })}>
                      {searching ? '在全部档案中搜索' : '查看全部档案'}
                    </button>
                  )}
                  {!searching && (activeNav.type === 'all' || activeNav.type === 'mount') && (
                    <button className="shell-button primary" disabled={scanning}
                      onClick={() => activeNav.type === 'mount' ? handleScanMount(activeNav.mountId) : handleScanAll()}>
                      {scanning ? '同步中…' : '重新扫描'}
                    </button>
                  )}
                </div>
              </div>
            ) : viewMode === 'grid' ? (
              <FileGrid
                entries={entries}
                selectedId={selectedEntry?.id ?? null}
                multiSelectedIds={multiSelect.selectedIds}
                isMultiSelectMode={multiSelect.isMultiSelectMode}
                onSelect={setSelectedEntry}
                onItemClick={handleItemClick}
                onToggleMultiSelect={multiSelect.toggleOne}
                onQuickLook={openQuickLook}
                onToggleStar={handleToggleStar}
                onReveal={handleRevealEntry}
              />
            ) : (
              <FileList
                entries={entries}
                selectedId={selectedEntry?.id ?? null}
                multiSelectedIds={multiSelect.selectedIds}
                isMultiSelectMode={multiSelect.isMultiSelectMode}
                onSelect={setSelectedEntry}
                onItemClick={handleItemClick}
                onToggleMultiSelect={multiSelect.toggleOne}
                onSelectAll={multiSelect.selectAll}
                onClearSelection={multiSelect.clearSelection}
                onQuickLook={openQuickLook}
                onToggleStar={handleToggleStar}
                onOpen={handleOpenEntry}
                onReveal={handleRevealEntry}
              />
            )}
            {!health && hasMounts && entries.length > 0 && totalEntries > entries.length && (
              <div className="flex items-center justify-center gap-3 py-5 text-[13px] text-[var(--ink-secondary)]">
                <span aria-live="polite">已显示 {entries.length} / {totalEntries} 项</span>
                <button
                  type="button"
                  disabled={loadingEntries}
                  onClick={loadMore}
                  className="cursor-pointer rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-4 py-2 hover:bg-[var(--bg-hover)] disabled:opacity-60"
                >
                  {loadingEntries ? '加载中...' : '加载更多'}
                </button>
              </div>
            )}
          </main>

          {selectedEntry && (
            <DetailDrawer
              key={selectedEntry.id}
              covered={commands || Boolean(quickLookEntry) || showAgent || !!aiIds || !!toolsTab || !!noteIds || showTags || !!inventory}
              onAnalyze={() => setAiIds([selectedEntry.id])}
              entry={selectedEntry}
              allTags={overview?.tags || []}
              onClose={() => setSelectedEntry(null)}
              onEntryUpdated={handleEntryUpdated}
              onToggleStar={handleToggleStar}
              onOpen={handleOpenEntry}
              onReveal={handleRevealEntry}
              onQuickLook={openQuickLook}
              onNotify={notify}
            />
          )}
        </div>
        {!health && hasMounts && overview && (
          <footer className="hidden h-10 shrink-0 items-center gap-4 border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-[var(--gutter)] text-[12px] text-[var(--ink-muted)] sm:flex">
            <span className="mr-auto min-w-0 truncate tabular-nums">
              {selectedEntry ? '已选中 ' + selectedEntry.name + ' · ' + formatBytes(selectedEntry.size)
                : activeNav.type === 'all' && !searching
                  ? overview.stats.total_files.toLocaleString() + ' 个文件 · ' + overview.stats.total_projects.toLocaleString() + ' 个工程'
                  : busy ? '加载中…' : '已显示 ' + entries.length.toLocaleString() + ' / ' + totalEntries.toLocaleString() + ' 项'}
            </span>
            {entries.length > 0 && (
              <div className="flex shrink-0 items-center gap-4">
                <span className="flex items-center gap-1.5"><kbd className="shell-key">← →</kbd> 移动</span>
                <span className="flex items-center gap-1.5"><kbd className="shell-key">Enter</kbd> 详情</span>
                <span className="flex items-center gap-1.5"><kbd className="shell-key">空格</kbd> 快览</span>
              </div>
            )}
          </footer>
        )}
      </div>

      {/* QuickLook (Space) Preview Modal */}
      {quickLookEntry && (
        <QuickLookModal
          entry={quickLookEntry}
          index={Math.max(0, entries.findIndex((e) => e.id === quickLookEntry.id))}
          total={health ? 1 : entries.length}
          onClose={() => setQuickLookEntry(null)}
          onPrev={() => stepEntry(-1, true)}
          onNext={() => stepEntry(1, true)}
          onToggleStar={handleToggleStar}
          onOpen={handleOpenEntry}
          onReveal={handleRevealEntry}
        />
      )}

      {/* Modals */}
      {commands && <Suspense fallback={null}>
        <CommandPalette data={overview} saved={saved} theme={theme} onClose={() => setCommands(false)}
          onExecute={() => {
            setCommands(false)
            setQuickLookEntry(null)
            setSelectedEntry(null)
            multiSelect.clearSelection()
          }}
          onApply={applySearch}
          onNavigate={(nav, query = '', entryId) => {
            applySearch({ nav, search: query, filters: {}, sortBy, sortDir })
            setJumpId(entryId ?? null)
          }}
          sortBy={sortBy} sortDir={sortDir}
          actions={{
            rules: () => setShowRules(true), tags: () => setShowTags(true),
            search: () => setToolsTab('find'), index: () => setToolsTab('index'), saved: () => setToolsTab('saved'),
            transfer: () => setTransfer({}), missing: () => setMissing({}), ai: () => setAiIds([]),
            agent: () => setShowAgent(true), discovery: openDiscovery,
            theme: () => setTheme(theme === 'light' ? 'dark' : 'light'),
          }} />
      </Suspense>}
      <Suspense fallback={null}>
        {missing && overview && <MissingModal mounts={overview.mounts} initialId={missing.mid} onClose={()=>setMissing(null)}
          onDone={(path,receipt)=>{
            setMissing(null)
            if(receipt) showReceipt('补充失联档案记录',1,receipt)
            applySearch({nav:{type:'all'},search:'"'+path+'"',filters:{},sortBy:'mtime',sortDir:'desc'})
            multiSelect.clearSelection()
            void fetchOverview()
          }}/>}
        {transfer && overview && <TransferModal mounts={overview.mounts} initialId={transfer.mid}
          currentId={activeNav.type==='mount'?activeNav.mountId:undefined}
          onClose={()=>setTransfer(null)}
          onDone={(mid,receipt)=>{
            setTransfer(null)
            showReceipt('恢复整理记录',receipt.updated,receipt)
            applySearch({nav:{type:'mount',mountId:mid},filters:{},search:'',sortBy:'mtime',sortDir:'desc'})
            multiSelect.clearSelection()
            void fetchOverview()
          }}/>}
        {inventory && <InventoryModal {...inventory} onClose={()=>setInventory(null)}
          onDone={()=>{setInventory(null);notify('已生成 CSV 清单，请查看下载')}}/>}
        {showRules && overview && <AutoTagRulesModal data={overview}
          onClose={() => setShowRules(false)}
          onUpdate={() => void fetchOverview()}
          onDone={result => {
            setShowRules(false)
            if (result.changed) showReceipt('自动规则补标', result.updated, result)
            else notify('没有需要补标的档案')
            void refreshAll()
          }} />}
        {showTags && <TagLibrary tags={overview?.tags ?? []} focus={activeNav.type==='tag'?activeNav.tagId:undefined}
          undo={tagUndo} onClose={()=>setShowTags(false)} onUpdate={(next,source,target)=>{
            setTagUndo(next)
            setActiveNav(nav=>nav.type==='tag' && nav.tagId===source ? target ? {type:'tag',tagId:target} : {type:'all'} : nav)
            void request<Saved[]>('/api/search/saved').then(setSaved).catch(()=>notify('常用搜索更新失败，请重新打开搜索工具'))
            void refreshAll()
          }}/>}
        {toolsTab && overview && <SearchTools initial={toolsTab} data={overview}
          state={{nav:activeNav,search,filters,sortBy,sortDir}}
          onClose={()=>setToolsTab(null)}
          onSaved={setSaved}
          onApply={applySearch}/>}
        {noteIds && <NoteDialog ids={noteIds} onClose={()=>setNoteIds(null)} onDone={result=>{
          showReceipt('批量备注',noteIds.length,result);setNoteIds(null);multiSelect.clearSelection();void refreshAll()
        }}/>}
      </Suspense>
      {aiIds && <Suspense fallback={<div role="status" className="fixed inset-0 grid place-items-center">正在打开智能整理…</div>}>
        <AssistantModal ids={aiIds} entries={health ? (selectedEntry ? [selectedEntry] : []) : entries}
          mounts={overview?.mounts ?? []} onClose={() => { setAiIds(null); queueAgentRefresh(true, true) }} />
      </Suspense>}
      {showAgent && <Suspense fallback={<div role="status" className="fixed inset-0 grid place-items-center">正在打开操作台…</div>}>
        <AgentWorkbenchModal
          connection={connection}
          revision={revision}
          pendingProposals={pendingProposals}
          onClose={() => setShowAgent(false)}
          onDecision={(proposal, message) => {
            localDecision.current = { id: proposal.id, status: proposal.status }
            notify(message)
            // The live stream owns refreshes while connected. Fall back during outages.
            if (connection !== 'connected') queueAgentRefresh(proposal.status !== 'rejected', true)
          }}
          onUndo={undoBatch}
          activeUndoToken={undo?.token}
          undoneToken={undoneToken}
          onNotify={notify}
          toast={toast}
        />
      </Suspense>}

      {showFilters && (
        <EntryFilterDialog
          value={filters}
          onApply={(next) => {
            setFilters(next)
            setShowFilters(false)
          }}
          onClose={() => setShowFilters(false)}
        />
      )}

      {showMountModal && (
        <MountModal
          defaultPath=""
          onClose={() => setShowMountModal(false)}
          onCreated={async (scan) => {
            notify(scan?.error || scan?.partial
              ? `目录已挂载，首次扫描未完成：${scan.error || '请检查目录'}`
              : scan ? '目录已挂载并完成首次扫描' : '目录已挂载，尚未扫描')
            await fetchOverview()
          }}
        />
      )}

      {showDiscoveryModal && (
        <DiscoveryModal
          onClose={() => setShowDiscoveryModal(false)}
          loadDiscovery={api.getLocalDiscovery}
          onStartIntake={handleStartIntake}
        />
      )}

      {collectionEditor && (
        <CollectionModal
          {...collectionEditor}
          collections={overview?.collections ?? []}
          tags={overview?.tags ?? []}
          onClose={() => setCollectionEditor(null)}
          onSaved={(saved) => {
            const editing = saved.id === collectionEditor.source?.id
            setCollectionEditor(null)
            setOverview((current) => current && {
              ...current,
              collections: editing
                ? current.collections.map((col) => col.id === saved.id ? saved : col)
                : [...current.collections, saved],
            })
            if (!editing) setActiveNav({ type: 'collection', collectionId: saved.id })
            notify((editing ? '已更新' : '已创建') + '「' + saved.name + '」')
            void fetchOverview()
          }}
        />
      )}

      {showMirrorModal && <Suspense fallback={null}>
        <MirrorModal
          activeNav={activeNav}
          search={search}
          filters={filters}
          scopeLabel={exportLabel}
          selectedEntryIds={mirrorEntryIds}
          onClose={() => {
            setShowMirrorModal(false)
            setMirrorEntryIds(undefined)
          }}
          onExported={() => {
            notify(
              mirrorEntryIds && mirrorEntryIds.length > 0
                ? `已为选中的 ${mirrorEntryIds.length} 项导出无损镜像`
                : '当前筛选已导出到镜像目录',
            )
            fetchOverview()
          }}
        />
      </Suspense>}

      {/* Floating Batch Action Bar */}
      {!health && (
        <BatchActionBar
          onNotes={setNoteIds}
          onSelectMatches={selectMatches}
          totalMatches={totalEntries}
          selectedVisible={orderedIds.filter(id=>multiSelect.selectedIds.has(id)).length}
          onAnalyze={setAiIds}
          selectedIds={multiSelect.selectedList}
          isBusy={undoing || selecting || busy}
          selectedCount={multiSelect.selectedCount}
          totalVisibleCount={entries.length}
          allTags={overview?.tags || []}
          allSelectedStarred={selectedEntriesSummary.allStarred}
          someSelectedStarred={selectedEntriesSummary.someStarred}
          onSelectAll={multiSelect.selectAll}
          onInvertSelection={multiSelect.invertSelection}
          onCopyPaths={copyPaths}
          onClearSelection={multiSelect.clearSelection}
          onBatchStar={handleBatchStar}
          onBatchTags={handleBatchTags}
          onCreateTag={handleCreateTagInline}
          onExportMirror={(ids) => {
            setMirrorEntryIds(ids)
            setShowMirrorModal(true)
          }}
          onNotify={notify}
        />
      )}

      {/* Subtle Bottom Toast */}
      {toast && !showAgent && (
        <div
          role="status"
          className={`fixed left-1/2 w-max max-w-[min(90vw,600px)] break-all -translate-x-1/2 z-[100] px-4 py-2 rounded-xl bg-[var(--ink-primary)] text-[var(--bg-surface)] text-[12.5px] font-medium shadow-lg animate-modal pointer-events-none transition-all ${
            multiSelect.isMultiSelectMode && !health ? 'bottom-24' : 'bottom-5'
          }`}
        >
          {toast}
        </div>
      )}
    </div>
  )
}

function UndoCountdown({ expires }: { expires: number }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  return <span className="shrink-0 tabular-nums opacity-80" aria-label="撤销剩余时间">
    {Math.max(0, Math.ceil((expires - now) / 1000))} 秒
  </span>
}

function Loading({ label }: { label: string }) {
  return (
    <div role="status" className="flex min-h-full items-center justify-center gap-2 py-8 text-[13px] text-[var(--ink-muted)]">
      <LoaderCircle className="animate-spin text-[var(--accent)]" size={17} />
      {label}…
    </div>
  )
}

function Welcome({ onMount, onDiscover }: { onMount: () => void; onDiscover: () => void }) {
  return (
    <div className="flex min-h-full flex-col items-center justify-center py-6 text-center">
      <svg viewBox="0 0 210 146" width="196" aria-hidden="true" className="mb-4 max-h-[22vh]">
        <ellipse cx="103" cy="133" rx="80" ry="5" fill="var(--accent-soft)" />
        <path d="M32 60q0-8 8-8h41l10 10h72q8 0 8 8v48q0 8-9 8H42q-10 0-10-9Z" fill="#9b4527" />
        <g transform="rotate(-14 70 73)">
          <rect x="51" y="23" width="64" height="81" rx="6" fill="#f6dfc9" stroke="#cfac90" />
          <rect x="60" y="33" width="46" height="34" rx="3" fill="#abc7c0" />
          <circle cx="70" cy="42" r="4" fill="#fff6d9" />
          <path d="m60 61 13-11 10 7 10-14 13 16v8H60Z" fill="#598477" />
        </g>
        <g transform="rotate(11 135 80)">
          <rect x="97" y="23" width="61" height="78" rx="6" fill="#eadff3" stroke="#b9a4c6" />
          <path d="M141 38v23l-8 2v-9l8-2M119 44l22-6v7l-22 6v17l-8 2v-9l8-2Z" fill="#876997" />
        </g>
        <g transform="rotate(-3 105 75)">
          <rect x="76" y="35" width="61" height="74" rx="5" fill="#fffbef" stroke="#d4baa4" />
          <path d="M86 47h22M86 55h40M86 62h32" stroke="#6988a4" strokeWidth="3.4" strokeLinecap="round" />
        </g>
        <path d="M32 77q-2-7 6-7h57l9 8h70q7 0 5 7l-10 39q-1 6-9 6H49q-8 0-9-8Z" fill="#c45b34" />
        <path d="m94 98 12-6 12 6-12 6ZM94 104l12 6 12-6" fill="none" stroke="#ffeadb" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <h1 className="font-display text-[26px] font-semibold">从一个文件夹开始</h1>
      <p className="mt-3 max-w-[360px] text-[14px] leading-6 text-[var(--ink-secondary)]">
        拾序在本机建立索引，自动按文件类型归类。<br />一键收纳常用资料，或手动挂载任意文件夹。
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-2.5">
        <button className="shell-button primary h-10" onClick={onDiscover}>
          <Sparkles size={16} />一键收纳本机资料
        </button>
        <button className="shell-button h-10 border border-[var(--border-strong)]" onClick={onMount}>
          <FolderPlus size={16} />手动选择文件夹
        </button>
      </div>
      <p className="mt-4 flex items-center gap-1.5 text-[12px] text-[var(--ink-muted)]">
        <ShieldCheck size={15} className="text-[var(--forest)]" />不会移动或重命名原文件
      </p>
    </div>
  )
}
