import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Folder,
  FolderTree,
  HardDrive,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react'
import { Dialog } from './Dialog'
import { MountSyncModeControl, type SyncMode } from './MountSyncModeControl'
import { formatBytes } from '../utils'
import type {
  DiscoverySource,
  IntakeRequest,
  LocalDiscoveryData,
  ScanJobStatus,
} from './discoveryTypes'

export interface DiscoveryModalProps {
  onClose: () => void
  loadDiscovery: () => Promise<LocalDiscoveryData>
  onStartIntake: (req: IntakeRequest) => Promise<ScanJobStatus>
}

function formatConflictNames(names: string[], fallback: string): string {
  const cleaned = names.map((s) => s.trim()).filter(Boolean)
  return cleaned.length > 0 ? cleaned.join('、') : fallback
}

export function DiscoveryModal({
  onClose,
  loadDiscovery,
  onStartIntake,
}: DiscoveryModalProps) {
  const [data, setData] = useState<LocalDiscoveryData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [submitError, setSubmitError] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [selectedIds, setSelectedIds] = useState<Set<string>>(() => new Set())
  const [foldProjects, setFoldProjects] = useState(true)
  const [useDriveNoiseFilter, setUseDriveNoiseFilter] = useState(true)
  const [driveSyncMode, setDriveSyncMode] = useState<SyncMode>('interval')
  const [driveSyncInterval, setDriveSyncInterval] = useState(30)
  const [showIgnores, setShowIgnores] = useState(false)

  const mountedRef = useRef(true)
  const requestSeqRef = useRef(0)
  const initializedRef = useRef(false)

  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const fetchDiscovery = useCallback(
    async (isRefresh = false) => {
      const seq = ++requestSeqRef.current
      if (isRefresh) {
        setRefreshing(true)
      } else {
        setLoading(true)
      }
      setLoadError('')
      try {
        const result = await loadDiscovery()
        if (!mountedRef.current || seq !== requestSeqRef.current) return
        setData(result)
        const readySources = result.sources.filter((s) => s.status === 'ready')
        const readyIdSet = new Set(readySources.map((s) => s.id))
        if (!initializedRef.current) {
          initializedRef.current = true
          setSelectedIds(
            new Set(readySources.filter((s) => s.recommended).map((s) => s.id)),
          )
        } else {
          setSelectedIds((prev) => {
            const next = new Set<string>()
            prev.forEach((id) => {
              if (readyIdSet.has(id)) next.add(id)
            })
            return next
          })
        }
      } catch (err) {
        if (!mountedRef.current || seq !== requestSeqRef.current) return
        setLoadError(err instanceof Error ? err.message : '探测本机目录失败，请重试')
      } finally {
        if (!mountedRef.current || seq !== requestSeqRef.current) return
        setLoading(false)
        setRefreshing(false)
      }
    },
    [loadDiscovery],
  )

  useEffect(() => {
    void fetchDiscovery(false)
  }, [fetchDiscovery])

  const sources = data?.sources ?? []
  const userFolders = useMemo(
    () => sources.filter((s) => s.kind === 'user_folder'),
    [sources],
  )
  const dataDrives = useMemo(
    () => sources.filter((s) => s.kind === 'data_drive'),
    [sources],
  )
  const readySources = useMemo(
    () => sources.filter((s) => s.status === 'ready'),
    [sources],
  )
  const selectedSources = useMemo(
    () => readySources.filter((s) => selectedIds.has(s.id)),
    [readySources, selectedIds],
  )

  const defaultIgnores = data?.default_drive_ignores ?? []
  const hasActiveJob = data?.active_job?.status === 'running'
  const selectedCount = selectedSources.length
  const canSelectUserFolders = readySources.some((s) => s.kind === 'user_folder')
  const canSubmit = !loading && !hasActiveJob && !submitting && selectedCount > 0

  const toggleSource = (id: string) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const selectUserFoldersOnly = () => {
    setSelectedIds(
      new Set(
        readySources
          .filter((s) => s.kind === 'user_folder')
          .map((s) => s.id),
      ),
    )
  }

  const selectAllReady = () => {
    setSelectedIds(new Set(readySources.map((s) => s.id)))
  }

  const clearSelection = () => {
    setSelectedIds(new Set())
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!canSubmit) return
    setSubmitting(true)
    setSubmitError('')
    try {
      const req: IntakeRequest = {
        items: selectedSources.map((source) => ({
          path: source.path,
          name: source.label,
          kind: source.kind,
        })),
        fold_projects: foldProjects,
        use_drive_noise_filter: useDriveNoiseFilter,
        drive_sync_mode: driveSyncMode,
        drive_sync_interval_minutes: driveSyncInterval,
      }
      await onStartIntake(req)
      if (mountedRef.current) onClose()
    } catch (err) {
      if (!mountedRef.current) return
      setSubmitError(err instanceof Error ? err.message : '启动后台收纳失败，请重试')
    } finally {
      if (mountedRef.current) setSubmitting(false)
    }
  }

  const renderSourceRow = (source: DiscoverySource) => {
    const isReady = source.status === 'ready'
    const isMounted = source.status === 'mounted'
    const isCovered = source.status === 'covered'
    const isContainsMounted = source.status === 'contains_mounted'
    const checked = isReady ? selectedIds.has(source.id) : isMounted
    const Icon = source.kind === 'data_drive' ? HardDrive : Folder

    const hasTotal = source.total_bytes != null && source.total_bytes > 0
    const usedBytes =
      hasTotal && source.free_bytes != null
        ? Math.max(0, source.total_bytes! - source.free_bytes)
        : null
    const usedPct =
      hasTotal && usedBytes != null
        ? Math.min(100, Math.max(0, Math.round((usedBytes / source.total_bytes!) * 100)))
        : null

    return (
      <label
        key={source.id}
        className={`flex min-w-0 items-start gap-2.5 rounded-xl border px-3 py-2.5 transition-colors ${
          isReady
            ? checked
              ? 'cursor-pointer border-[var(--accent)] bg-[var(--accent-soft)]'
              : 'cursor-pointer border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)]'
            : 'cursor-not-allowed border-[var(--border-subtle)] bg-[var(--bg-canvas)] opacity-80'
        }`}
      >
        <input
          type="checkbox"
          checked={checked}
          disabled={!isReady || submitting}
          onChange={() => {
            if (isReady) toggleSource(source.id)
          }}
          className="mt-1 shrink-0 accent-[var(--accent)] disabled:cursor-not-allowed"
        />

        <span
          className={`mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg ${
            isMounted
              ? 'bg-[var(--forest-soft)] text-[var(--forest)]'
              : isReady && checked
                ? 'bg-[var(--bg-elevated)] text-[var(--accent)]'
                : 'bg-[var(--bg-canvas)] text-[var(--ink-secondary)]'
          }`}
        >
          <Icon size={16} />
        </span>

        <div className="min-w-0 flex-1 space-y-1">
          <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-2 gap-y-1">
            <div className="flex min-w-0 flex-wrap items-center gap-1.5">
              <span className="text-[13px] font-medium text-[var(--ink-primary)]">
                {source.label}
              </span>
              {isReady && source.recommended && (
                <span className="rounded-md bg-[var(--accent-soft)] px-1.5 py-0.5 text-[10.5px] font-medium text-[var(--accent)]">
                  推荐
                </span>
              )}
              {isMounted && (
                <span className="inline-flex items-center gap-1 rounded-md bg-[var(--forest-soft)] px-1.5 py-0.5 text-[10.5px] font-medium text-[var(--forest)]">
                  <CheckCircle2 size={11} />
                  已挂载
                </span>
              )}
              {isCovered && (
                <span className="rounded-md bg-[var(--amber-soft)] px-1.5 py-0.5 text-[10.5px] font-medium text-[var(--amber)] break-all">
                  已被「{formatConflictNames(source.conflict_mount_names, '已挂载目录')}」包含
                </span>
              )}
              {isContainsMounted && (
                <span className="rounded-md bg-[var(--amber-soft)] px-1.5 py-0.5 text-[10.5px] font-medium text-[var(--amber)] break-all">
                  包含已挂载目录：{formatConflictNames(source.conflict_mount_names, '已有子目录')}
                </span>
              )}
            </div>

            {source.kind === 'data_drive' && hasTotal && (
              <div className="flex shrink-0 flex-col items-end gap-0.5 text-[11px] text-[var(--ink-secondary)] font-mono-num">
                <span className="whitespace-nowrap">
                  {usedBytes != null
                    ? `已用 ${formatBytes(usedBytes)} / 总计 ${formatBytes(source.total_bytes!)}`
                    : `总计 ${formatBytes(source.total_bytes!)}`}
                </span>
                {usedPct != null && (
                  <span
                    className="h-1 w-24 overflow-hidden rounded-full bg-[var(--border-subtle)]"
                    aria-hidden="true"
                  >
                    <span
                      className="block h-full rounded-full bg-[var(--accent)] opacity-75"
                      style={{ width: `${usedPct}%` }}
                    />
                  </span>
                )}
              </div>
            )}
          </div>

          <div
            className="truncate text-[11.5px] text-[var(--ink-muted)] font-mono-num"
            title={source.path}
          >
            {source.path}
          </div>

          {source.hint && (
            <div className="fx-sub text-[11.5px] leading-snug">{source.hint}</div>
          )}
        </div>
      </label>
    )
  }

  return (
    <Dialog kind="collection" label="一键收纳本机资料" onClose={onClose} locked={submitting}>
      <header className="fx-header">
        <div className="flex min-w-0 items-center gap-2.5">
          <Sparkles size={18} className="shrink-0 text-[var(--accent)]" />
          <div className="min-w-0">
            <h2 className="truncate">一键收纳本机资料</h2>
            <p className="fx-sub truncate max-sm:hidden">
              自动探测常用资料目录与数据盘，后台静默建立只读索引
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          disabled={submitting}
          aria-label="关闭一键收纳"
          className="fx-btn fx-icon"
        >
          <X size={18} />
        </button>
      </header>

      <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
        {hasActiveJob && (
          <div
            role="status"
            className="flex shrink-0 items-start gap-2 border-b border-[var(--border-subtle)] bg-[var(--amber-soft)] px-4 py-2.5 text-[12px] text-[var(--amber)] sm:px-5"
          >
            <AlertCircle size={15} className="mt-0.5 shrink-0" />
            <span className="min-w-0 flex-1">
              后台正在扫描其他目录，请等待当前扫描完成或取消后再启动新的批量收纳
            </span>
          </div>
        )}

        <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-2 sm:px-5">
          <span className="text-[12px] font-medium text-[var(--ink-secondary)] font-mono-num">
            已选 <strong className="text-[var(--ink-primary)]">{selectedCount}</strong> 项
            {readySources.length > 0 && ` / 可收纳 ${readySources.length} 项`}
          </span>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              disabled={loading || submitting || !canSelectUserFolders}
              onClick={selectUserFoldersOnly}
              className="fx-btn fx-outline min-h-[30px] px-2.5 py-1 text-[11.5px]"
            >
              仅选个人资料
            </button>
            <button
              type="button"
              disabled={loading || submitting || readySources.length === 0}
              onClick={selectAllReady}
              className="fx-btn fx-outline min-h-[30px] px-2.5 py-1 text-[11.5px]"
            >
              全选可收纳项
            </button>
            <button
              type="button"
              disabled={loading || submitting || selectedCount === 0}
              onClick={clearSelection}
              className="fx-btn min-h-[30px] px-2.5 py-1 text-[11.5px]"
            >
              清空选择
            </button>
            <button
              type="button"
              disabled={loading || refreshing || submitting}
              onClick={() => void fetchDiscovery(true)}
              aria-label="重新探测本机目录"
              title="重新探测"
              className="fx-btn fx-icon fx-outline min-h-[30px] min-w-[30px]"
            >
              <RefreshCw size={14} className={refreshing ? 'animate-spin motion-reduce:animate-none' : ''} />
            </button>
          </div>
        </div>

        <div className="fx-scroll px-4 py-3.5 sm:px-5">
          {loading ? (
            <div className="flex min-h-[220px] flex-col items-center justify-center gap-2.5 text-[var(--ink-secondary)]">
              <Loader2 size={22} className="animate-spin text-[var(--accent)] motion-reduce:animate-none" />
              <span className="text-[12.5px]">正在探测本机资料目录与磁盘…</span>
            </div>
          ) : loadError ? (
            <div className="flex min-h-[220px] flex-col items-center justify-center gap-3 text-center">
              <p role="alert" className="fx-error max-w-md break-all">
                {loadError}
              </p>
              <button
                type="button"
                onClick={() => void fetchDiscovery(false)}
                className="fx-btn fx-outline"
              >
                <RefreshCw size={14} />
                <span>重试探测</span>
              </button>
            </div>
          ) : sources.length === 0 ? (
            <div className="flex min-h-[220px] flex-col items-center justify-center gap-2 text-center text-[var(--ink-secondary)]">
              <FolderTree size={28} className="text-[var(--ink-muted)]" />
              <p className="text-[13px] font-medium text-[var(--ink-primary)]">
                暂未发现可自动收纳的本机目录
              </p>
              <p className="fx-sub max-w-sm">
                你可以点击右上角刷新重试，或使用「挂载目录」手动指定文件夹路径。
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {userFolders.length > 0 && (
                <section className="space-y-2" aria-label="常用个人资料目录">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="flex items-center gap-1.5 text-[12.5px] font-semibold text-[var(--ink-primary)]">
                      <Folder size={14} className="text-[var(--accent)]" />
                      <span>常用个人资料目录</span>
                    </h3>
                    <span className="fx-sub text-[11px] font-mono-num">
                      {userFolders.length} 项
                    </span>
                  </div>
                  <div className="space-y-2">{userFolders.map(renderSourceRow)}</div>
                </section>
              )}

              {dataDrives.length > 0 && (
                <section className="space-y-2" aria-label="本机数据磁盘">
                  <div className="flex items-center justify-between gap-2">
                    <h3 className="flex items-center gap-1.5 text-[12.5px] font-semibold text-[var(--ink-primary)]">
                      <HardDrive size={14} className="text-[var(--accent)]" />
                      <span>本机数据磁盘</span>
                    </h3>
                    <span className="fx-sub text-[11px] font-mono-num">
                      {dataDrives.length} 项
                    </span>
                  </div>
                  <div className="space-y-2">{dataDrives.map(renderSourceRow)}</div>
                </section>
              )}
            </div>
          )}
        </div>

        <div className="shrink-0 space-y-2 border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-4 py-2.5 sm:px-5">
          <label className="flex cursor-pointer items-start gap-2 text-[12px] text-[var(--ink-primary)]">
            <input
              type="checkbox"
              checked={foldProjects}
              disabled={submitting}
              onChange={(e) => setFoldProjects(e.target.checked)}
              className="mt-0.5 shrink-0 accent-[var(--accent)]"
            />
            <span className="min-w-0 font-medium">开启工程目录智能折叠保护（推荐）</span>
          </label>

          <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1.5">
            <label className="flex min-w-0 cursor-pointer items-start gap-2 text-[12px] text-[var(--ink-primary)]">
              <input
                type="checkbox"
                checked={useDriveNoiseFilter}
                disabled={submitting}
                onChange={(e) => setUseDriveNoiseFilter(e.target.checked)}
                className="mt-0.5 shrink-0 accent-[var(--accent)]"
              />
              <span className="min-w-0 font-medium">
                自动跳过系统目录、缓存与敏感凭据目录（强烈推荐）
              </span>
            </label>

            {defaultIgnores.length > 0 && (
              <button
                type="button"
                onClick={() => setShowIgnores((v) => !v)}
                aria-expanded={showIgnores}
                className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-md px-1.5 py-0.5 text-[11.5px] font-medium text-[var(--accent)] hover:bg-[var(--accent-soft)]"
              >
                <span>查看忽略规则（{defaultIgnores.length} 项）</span>
                {showIgnores ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
              </button>
            )}
          </div>

          {showIgnores && defaultIgnores.length > 0 && (
            <div className="flex max-h-24 flex-wrap gap-1.5 overflow-y-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2">
              {defaultIgnores.map((pattern) => (
                <span
                  key={pattern}
                  className="rounded-md border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[11px] text-[var(--ink-secondary)] font-mono-num break-all"
                >
                  {pattern}
                </span>
              ))}
            </div>
          )}

          {dataDrives.length > 0 && (
            <MountSyncModeControl
              variant="card"
              title="数据盘同步方式"
              description="个人资料目录默认实时监听；整块数据盘推荐定时同步或仅手动同步，减轻后台读写压力。"
              mode={driveSyncMode}
              intervalMinutes={driveSyncInterval}
              disabled={submitting}
              onChange={(mode, minutes) => {
                setDriveSyncMode(mode)
                setDriveSyncInterval(minutes)
              }}
            />
          )}
        </div>

        {submitError && (
          <p role="alert" className="fx-error mx-4 mb-2.5 max-h-[20dvh] overflow-auto sm:mx-5">
            {submitError}
          </p>
        )}

        <footer className="fx-footer flex-wrap gap-y-2">
          <div className="flex min-w-0 items-center gap-1.5 text-[11.5px] text-[var(--forest)]">
            <ShieldCheck size={14} className="shrink-0" />
            <span className="min-w-0">只读建立索引，绝不移动或修改原文件</span>
          </div>

          <div className="ml-auto flex shrink-0 items-center gap-2">
            <button
              type="button"
              className="fx-btn"
              disabled={submitting}
              onClick={onClose}
            >
              取消
            </button>
            <button
              type="submit"
              disabled={!canSubmit}
              className="fx-btn fx-main whitespace-nowrap"
            >
              {submitting ? (
                <>
                  <Loader2 size={14} className="animate-spin motion-reduce:animate-none" />
                  <span>正在启动…</span>
                </>
              ) : (
                <span>开始后台收纳（已选 {selectedCount} 项）</span>
              )}
            </button>
          </div>
        </footer>
      </form>
    </Dialog>
  )
}
