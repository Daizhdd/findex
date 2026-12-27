import { useCallback, useEffect, useState } from 'react'
import {
  AlertCircle,
  ArrowUpRight,
  Calendar,
  Clock,
  FileCode2,
  FolderOpen,
  HardDrive,
  Layers,
  LoaderCircle,
  RefreshCw,
  ShieldCheck,
  Star,
  Tag,
} from 'lucide-react'
import { request } from '../api'
import type { NavSection } from '../types'
import { CATEGORY_STYLE, formatBytes, formatDateTime } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import type { EntryFilters } from './entryFiltersModel'
import type { SearchState } from './searchState'

interface SpaceBucket {
  label: string
  bytes: number
  count: number
  filters: EntryFilters
  nav: NavSection
}

interface CategoryBucket extends SpaceBucket {
  key: string
}

interface MountBucket extends SpaceBucket {
  id: number
  path: string
}

interface ExtensionBucket extends SpaceBucket {
  ext: string
  clickable: boolean
}

interface FolderBucket extends SpaceBucket {
  mount_id: number
  mount_name: string
  folder: string
}

export interface SpaceReportData {
  total: SpaceBucket
  files: SpaceBucket
  projects: SpaceBucket
  categories: CategoryBucket[]
  mounts: MountBucket[]
  extensions: ExtensionBucket[]
  folders: FolderBucket[]
  age: SpaceBucket[]
  size: SpaceBucket[]
  months: SpaceBucket[]
  untagged: SpaceBucket
  large: SpaceBucket
  starred: SpaceBucket
  missing: { amount: number; annotated: number }
  active_mount_count: number
}

type MetricMode = 'bytes' | 'count'

interface SpaceReportProps {
  onMissing: () => void
  revision: string | null
  onApply: (state: SearchState) => void
  onMount: () => void
}

function pct(part: number, total: number): string {
  if (!total || !part) return '0%'
  const ratio = (part / total) * 100
  if (ratio < 0.1) return '<0.1%'
  return ratio >= 10 ? `${Math.round(ratio)}%` : `${ratio.toFixed(1)}%`
}

function barWidth(part: number, max: number): string {
  if (!part || !max) return '0%'
  return `${Math.max(3, Math.round((part / max) * 100))}%`
}

function shortMonthLabel(ym: string, index: number, list: SpaceBucket[]): string {
  const [year, month] = ym.split('-')
  const prevYear = index > 0 ? list[index - 1].label.split('-')[0] : ''
  if (index === 0 || year !== prevYear) return `${year.slice(2)}/${month}`
  return `${Number(month)}月`
}

export function SpaceReport({ revision, onApply, onMount, onMissing }: SpaceReportProps) {
  const [data, setData] = useState<SpaceReportData | null>(null)
  const [loadedAt, setLoadedAt] = useState<number>(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [metric, setMetric] = useState<MetricMode>('bytes')
  const [reloadTick, setReloadTick] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    request<SpaceReportData>('/api/space-report', { signal: controller.signal })
      .then((res) => {
        if (controller.signal.aborted) return
        setData(res)
        setLoadedAt(Date.now() / 1000)
      })
      .catch((err) => {
        if (controller.signal.aborted) return
        setError(err instanceof Error ? err.message : '无法读取空间分析数据')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [revision, reloadTick])

  const drill = useCallback(
    (bucket: SpaceBucket, sortBy: SearchState['sortBy'] = 'size') => {
      onApply({
        nav: bucket.nav,
        search: '',
        filters: bucket.filters || {},
        sortBy,
        sortDir: 'desc',
      })
    },
    [onApply],
  )

  if (!data && error) {
    return (
      <div role="alert" className="py-20 text-center text-[13px] text-[var(--crimson)]">
        空间分析加载失败：{error}
        <button
          onClick={() => setReloadTick((v) => v + 1)}
          className="ml-3 underline cursor-pointer"
        >
          重试
        </button>
      </div>
    )
  }

  if (!data) {
    return (
      <div role="status" className="py-20 flex items-center justify-center gap-2 text-[13px] text-[var(--ink-secondary)]">
        <LoaderCircle className="size-4 animate-spin text-[var(--accent)]" />
        正在汇总本地索引空间分布…
      </div>
    )
  }

  if (data.active_mount_count === 0) {
    return (
      <div className="flex min-h-[340px] flex-col items-center justify-center gap-3 py-12 text-center">
        <div className="rounded-2xl bg-[var(--accent-soft)] p-3.5 text-[var(--accent)]">
          <HardDrive size={28} />
        </div>
        <h2 className="text-[17px] font-semibold text-[var(--ink-primary)]">还没有可分析的挂载目录</h2>
        <p className="max-w-md text-[13px] leading-6 text-[var(--ink-secondary)]">
          挂载常用资料目录后，空间分析会直接基于本地索引瞬时生成分类、体积、扩展名与时间分布图，无需二次扫描磁盘。
        </p>
        <button onClick={onMount} className="btn-primary mt-1">
          <FolderOpen size={15} />
          挂载目录
        </button>
      </div>
    )
  }

  const totalMetric = metric === 'bytes' ? data.total.bytes : data.total.count
  const val = (b: SpaceBucket) => (metric === 'bytes' ? b.bytes : b.count)
  const fmtPrimary = (b: SpaceBucket) =>
    metric === 'bytes' ? formatBytes(b.bytes) : `${b.count.toLocaleString()} 项`
  const fmtSecondary = (b: SpaceBucket) =>
    metric === 'bytes' ? `${b.count.toLocaleString()} 项` : formatBytes(b.bytes)

  const sortedCategories = [...data.categories].sort((a, b) => val(b) - val(a) || b.bytes - a.bytes)
  const sortedMounts = [...data.mounts].sort((a, b) => val(b) - val(a) || b.bytes - a.bytes)
  const sortedExtensions = [...data.extensions].sort((a, b) => val(b) - val(a) || b.bytes - a.bytes)
  const sortedFolders = [...data.folders].sort((a, b) => val(b) - val(a) || b.bytes - a.bytes)

  const maxCat = Math.max(1, ...sortedCategories.map(val))
  const maxMount = Math.max(1, ...sortedMounts.map(val))
  const maxSize = Math.max(1, ...data.size.map(val))
  const maxAge = Math.max(1, ...data.age.map(val))
  const maxMonth = Math.max(1, ...data.months.map(val))
  const maxExt = Math.max(1, ...sortedExtensions.map(val))
  const maxFolder = Math.max(1, ...sortedFolders.map(val))

  return (
    <div className="@container space-y-5 max-w-6xl pb-6">
      {/* Top Toolbar */}
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[var(--forest)]">
              <ShieldCheck size={16} />
              只读索引统计
            </span>
            <span className="rounded-md bg-[var(--forest-soft)] px-2 py-0.5 text-[12px] font-medium text-[var(--forest)]">
              零磁盘扫描
            </span>
            {loadedAt > 0 && (
              <span className="text-[12px] text-[var(--ink-muted)] font-mono-num">
                {formatDateTime(loadedAt)}
              </span>
            )}
          </div>
          <p className="text-[12px] text-[var(--ink-muted)]">
            统计已启用的 {data.active_mount_count} 个挂载目录，点击任意卡片或条形图可直接定位对应档案。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="统计维度"
            className="inline-flex rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-0.5 text-[12.5px]"
          >
            <button
              type="button"
              aria-pressed={metric === 'bytes'}
              onClick={() => setMetric('bytes')}
              className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                metric === 'bytes'
                  ? 'bg-[var(--accent)] text-[var(--on-accent)]'
                  : 'text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]'
              }`}
            >
              按占用空间
            </button>
            <button
              type="button"
              aria-pressed={metric === 'count'}
              onClick={() => setMetric('count')}
              className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                metric === 'count'
                  ? 'bg-[var(--accent)] text-[var(--on-accent)]'
                  : 'text-[var(--ink-secondary)] hover:text-[var(--ink-primary)]'
              }`}
            >
              按档案数量
            </button>
          </div>
          <button
            type="button"
            onClick={() => setReloadTick((v) => v + 1)}
            disabled={loading}
            className="shell-button border border-[var(--border-strong)] bg-[var(--bg-surface)]"
          >
            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} />
            {loading ? '刷新中' : '刷新'}
          </button>
        </div>
      </header>

      {error && (
        <p role="alert" className="text-[12.5px] text-[var(--crimson)]">
          刷新失败，当前保留上次统计结果：{error}
        </p>
      )}

      {data.missing.amount > 0 && (
        <div
          role="status"
          className="flex flex-wrap items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--amber-soft)] px-3.5 py-2.5 text-[12.5px] text-[var(--amber)]"
        >
          <AlertCircle size={15} className="shrink-0" />
          <span>
            最近同步时有 <strong className="font-mono-num">{data.missing.amount.toLocaleString()}</strong> 项未再收录，不计入活跃空间。
            {data.missing.annotated > 0
              ? `其中 ${data.missing.annotated.toLocaleString()} 项保留有星标、备注或非自动标签。`
              : '未批注条目在失联 30 天后随完整同步清理。'}
          </span>
          <button className="ml-auto underline underline-offset-2" onClick={onMissing}>查看失联档案</button>
        </div>
      )}

      {/* KPI Summary Cards */}
      <div className="grid grid-cols-1 @min-[480px]:grid-cols-2 @min-[860px]:grid-cols-4 gap-3">
        <button
          type="button"
          onClick={() => drill(data.total, 'size')}
          className="group text-left rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-elevated)]"
        >
          <div className="flex items-center justify-between text-[12px] text-[var(--ink-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <Layers className="size-4 text-[var(--accent)]" />
              全部活跃档案
            </span>
            <ArrowUpRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100 text-[var(--ink-muted)]" />
          </div>
          <div className="mt-2 font-mono-num text-[22px] font-semibold text-[var(--ink-primary)]">
            {fmtPrimary(data.total)}
          </div>
          <div className="mt-1 text-[12px] text-[var(--ink-muted)] font-mono-num">
            {data.files.count.toLocaleString()} 单文件 · {data.projects.count.toLocaleString()} 工程
          </div>
        </button>

        <button
          type="button"
          onClick={() => drill(data.large, 'size')}
          disabled={data.large.count === 0}
          className="group text-left rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-elevated)] disabled:opacity-65"
        >
          <div className="flex items-center justify-between text-[12px] text-[var(--ink-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <HardDrive className="size-4 text-[var(--crimson)]" />
              100 MB+ 大档案
            </span>
            <ArrowUpRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100 text-[var(--ink-muted)]" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[22px] font-semibold text-[var(--ink-primary)]">
              {fmtPrimary(data.large)}
            </span>
            <span className="text-[12px] font-mono-num text-[var(--crimson)]">
              {pct(val(data.large), totalMetric)}
            </span>
          </div>
          <div className="mt-1 text-[12px] text-[var(--ink-muted)] font-mono-num">
            {fmtSecondary(data.large)}
          </div>
        </button>

        <button
          type="button"
          onClick={() => drill(data.untagged, 'size')}
          disabled={data.untagged.count === 0}
          className="group text-left rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-elevated)] disabled:opacity-65"
        >
          <div className="flex items-center justify-between text-[12px] text-[var(--ink-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <Tag className="size-4 text-[var(--cobalt)]" />
              尚未打标签
            </span>
            <ArrowUpRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100 text-[var(--ink-muted)]" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[22px] font-semibold text-[var(--ink-primary)]">
              {data.untagged.count.toLocaleString()} 项
            </span>
            <span className="text-[12px] font-mono-num text-[var(--cobalt)]">
              {pct(data.untagged.count, data.total.count)}
            </span>
          </div>
          <div className="mt-1 text-[12px] text-[var(--ink-muted)] font-mono-num">
            共 {formatBytes(data.untagged.bytes)}
          </div>
        </button>

        <button
          type="button"
          onClick={() => drill(data.starred, 'mtime')}
          disabled={data.starred.count === 0}
          className="group text-left rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-elevated)] disabled:opacity-65"
        >
          <div className="flex items-center justify-between text-[12px] text-[var(--ink-muted)]">
            <span className="inline-flex items-center gap-1.5">
              <Star className="size-4 text-[var(--amber)]" />
              星标收藏
            </span>
            <ArrowUpRight className="size-3.5 opacity-0 transition-opacity group-hover:opacity-100 text-[var(--ink-muted)]" />
          </div>
          <div className="mt-2 flex items-baseline gap-2">
            <span className="font-mono-num text-[22px] font-semibold text-[var(--ink-primary)]">
              {data.starred.count.toLocaleString()} 项
            </span>
            <span className="text-[12px] font-mono-num text-[var(--amber)]">
              {pct(data.starred.count, data.total.count)}
            </span>
          </div>
          <div className="mt-1 text-[12px] text-[var(--ink-muted)] font-mono-num">
            共 {formatBytes(data.starred.bytes)}
          </div>
        </button>
      </div>

      {/* Category Composition */}
      <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
        <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)]">
            分类构成
          </h3>
          <span className="text-[12px] text-[var(--ink-muted)]">
            共 {sortedCategories.length} 类 · 点击分类查看对应列表
          </span>
        </div>

        {sortedCategories.length === 0 ? (
          <p className="p-5 text-[12.5px] text-[var(--ink-muted)]">当前索引暂无活跃档案。</p>
        ) : (
          <div className="p-4 space-y-4">
            {/* Stacked proportion bar */}
            <div
              className="flex h-3 w-full overflow-hidden rounded-full bg-[var(--bg-canvas)] gap-0.5"
              role="img"
              aria-label="各分类占比分布条"
            >
              {sortedCategories.map((cat) => {
                const value = val(cat)
                if (value <= 0 || totalMetric <= 0) return null
                const widthPct = (value / totalMetric) * 100
                const color = CATEGORY_STYLE[cat.key]?.colorVar ?? 'var(--accent)'
                return (
                  <button
                    key={cat.key}
                    type="button"
                    onClick={() => drill(cat, 'size')}
                    style={{ width: `${Math.max(widthPct, 0.8)}%`, backgroundColor: color }}
                    title={`${cat.label}：${formatBytes(cat.bytes)} · ${cat.count.toLocaleString()} 项 (${pct(value, totalMetric)})`}
                    className="h-full transition-opacity hover:opacity-80 first:rounded-l-full last:rounded-r-full"
                    aria-label={`${cat.label} ${pct(value, totalMetric)}`}
                  />
                )
              })}
            </div>

            <div className="grid grid-cols-1 @min-[700px]:grid-cols-2 gap-2">
              {sortedCategories.map((cat) => {
                const style = CATEGORY_STYLE[cat.key]
                const color = style?.colorVar ?? 'var(--accent)'
                return (
                  <button
                    key={cat.key}
                    type="button"
                    onClick={() => drill(cat, 'size')}
                    className="rounded-lg border border-transparent px-3 py-2 text-left transition-colors hover:border-[var(--border-subtle)] hover:bg-[var(--bg-hover)]/50"
                  >
                    <div className="flex items-center justify-between gap-2 text-[12.5px]">
                      <span className="flex items-center gap-2 min-w-0">
                        <CategoryIcon category={cat.key} className="size-3.5 shrink-0" />
                        <span className="font-medium text-[var(--ink-primary)] truncate">
                          {cat.label}
                        </span>
                        <span className="font-mono-num text-[11.5px] text-[var(--ink-muted)]">
                          {pct(val(cat), totalMetric)}
                        </span>
                      </span>
                      <span className="font-mono-num text-[12px] text-[var(--ink-secondary)] shrink-0">
                        {fmtPrimary(cat)}
                        <span className="ml-1.5 text-[11px] text-[var(--ink-muted)]">
                          ({fmtSecondary(cat)})
                        </span>
                      </span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{ width: barWidth(val(cat), maxCat), backgroundColor: color }}
                      />
                    </div>
                  </button>
                )
              })}
            </div>
          </div>
        )}
      </section>

      {/* Mounts & Size Distribution */}
      <div className="grid grid-cols-1 @min-[760px]:grid-cols-2 gap-5">
        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)] flex items-center gap-1.5">
              <FolderOpen size={15} className="text-[var(--accent)]" />
              挂载目录分布
            </h3>
            <span className="text-[11.5px] text-[var(--ink-muted)]">{sortedMounts.length} 个目录</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[340px] overflow-y-auto">
            {sortedMounts.map((mount) => (
              <button
                key={mount.id}
                type="button"
                onClick={() => drill(mount, 'size')}
                className="w-full px-4 py-2.5 text-left transition-colors hover:bg-[var(--bg-hover)]/50"
              >
                <div className="flex items-center justify-between gap-2 text-[12.5px]">
                  <span className="font-medium text-[var(--ink-primary)] truncate">
                    {mount.label}
                  </span>
                  <span className="font-mono-num text-[12px] text-[var(--ink-secondary)] shrink-0">
                    {fmtPrimary(mount)}
                    <span className="ml-1.5 text-[11px] text-[var(--ink-muted)]">
                      {pct(val(mount), totalMetric)}
                    </span>
                  </span>
                </div>
                <div className="mt-0.5 flex items-center justify-between gap-2 text-[11px] text-[var(--ink-muted)]">
                  <span className="truncate" title={mount.path}>
                    {mount.path}
                  </span>
                  <span className="font-mono-num shrink-0">{fmtSecondary(mount)}</span>
                </div>
                <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[var(--accent)]/80"
                    style={{ width: barWidth(val(mount), maxMount) }}
                  />
                </div>
              </button>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)] flex items-center gap-1.5">
              <HardDrive size={15} className="text-[var(--cobalt)]" />
              体积分段分布
            </h3>
            <span className="text-[11.5px] text-[var(--ink-muted)]">按单条目逻辑大小</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)]">
            {data.size.map((item) => (
              <button
                key={item.label}
                type="button"
                disabled={item.count === 0}
                onClick={() => drill(item, 'size')}
                className="w-full px-4 py-2.5 text-left transition-colors hover:bg-[var(--bg-hover)]/50 disabled:opacity-45"
              >
                <div className="flex items-center justify-between gap-2 text-[12.5px]">
                  <span className="font-medium text-[var(--ink-primary)]">{item.label}</span>
                  <span className="font-mono-num text-[12px] text-[var(--ink-secondary)]">
                    {fmtPrimary(item)}
                    <span className="ml-1.5 text-[11px] text-[var(--ink-muted)]">
                      ({fmtSecondary(item)})
                    </span>
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[var(--cobalt)]/80"
                    style={{ width: barWidth(val(item), maxSize) }}
                  />
                </div>
              </button>
            ))}
          </div>
        </section>
      </div>

      {/* Extensions & Hot Folders */}
      <div className="grid grid-cols-1 @min-[760px]:grid-cols-2 gap-5">
        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)] flex items-center gap-1.5">
              <FileCode2 size={15} className="text-[var(--plum)]" />
              主要扩展名 Top 12
            </h3>
            <span className="text-[11.5px] text-[var(--ink-muted)]">仅统计散落单文件</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[340px] overflow-y-auto">
            {sortedExtensions.length === 0 ? (
              <p className="p-4 text-[12.5px] text-[var(--ink-muted)]">暂无带扩展名的单文件。</p>
            ) : (
              sortedExtensions.map((item) => (
                <button
                  key={item.ext}
                  type="button"
                  disabled={!item.clickable}
                  onClick={() => drill(item, 'size')}
                  className="w-full px-4 py-2.5 text-left transition-colors hover:bg-[var(--bg-hover)]/50 disabled:opacity-60"
                >
                  <div className="flex items-center justify-between gap-2 text-[12.5px]">
                    <span className="inline-flex items-center gap-2 min-w-0">
                      <span className="rounded bg-[var(--plum-soft)] px-1.5 py-0.5 font-mono-num text-[11.5px] font-semibold text-[var(--plum)]">
                        {item.label}
                      </span>
                      <span className="font-mono-num text-[11.5px] text-[var(--ink-muted)]">
                        {pct(val(item), totalMetric)}
                      </span>
                    </span>
                    <span className="font-mono-num text-[12px] text-[var(--ink-secondary)] shrink-0">
                      {fmtPrimary(item)}
                      <span className="ml-1.5 text-[11px] text-[var(--ink-muted)]">
                        ({fmtSecondary(item)})
                      </span>
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[var(--plum)]/80"
                      style={{ width: barWidth(val(item), maxExt) }}
                    />
                  </div>
                </button>
              ))
            )}
          </div>
        </section>

        <section className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)] flex items-center gap-1.5">
              <Layers size={15} className="text-[var(--forest)]" />
              一级目录占用 Top 10
            </h3>
            <span className="text-[11.5px] text-[var(--ink-muted)]">点击查看对应档案</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)] max-h-[340px] overflow-y-auto">
            {sortedFolders.length === 0 ? (
              <p className="p-4 text-[12.5px] text-[var(--ink-muted)]">暂无目录占用数据。</p>
            ) : (
              sortedFolders.map((item) => (
                <button
                  key={`${item.mount_id}:${item.folder}`}
                  type="button"
                  title={item.folder ? item.mount_name + ' / ' + item.folder : item.mount_name + ' · 仅根目录直属档案'}
                  onClick={() => drill(item, 'size')}
                  className="w-full px-4 py-2.5 text-left transition-colors hover:bg-[var(--bg-hover)]/50"
                >
                  <div className="flex items-center justify-between gap-2 text-[12.5px]">
                    <span className="flex items-center gap-1.5 min-w-0">
                      <span className="font-medium text-[var(--ink-primary)] truncate">
                        {item.label}
                      </span>
                      <span className="max-w-[45%] shrink-0 truncate rounded bg-[var(--bg-canvas)] border border-[var(--border-subtle)] px-1.5 py-0.5 text-[10.5px] text-[var(--ink-muted)]">
                        {item.mount_name}
                      </span>
                    </span>
                    <span className="font-mono-num text-[12px] text-[var(--ink-secondary)] shrink-0">
                      {fmtPrimary(item)}
                      <span className="ml-1.5 text-[11px] text-[var(--ink-muted)]">
                        ({fmtSecondary(item)})
                      </span>
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[var(--forest)]/80"
                      style={{ width: barWidth(val(item), maxFolder) }}
                    />
                  </div>
                </button>
              ))
            )}
          </div>
        </section>
      </div>

      {/* Timeline & Age */}
      <div className="grid grid-cols-1 @min-[860px]:grid-cols-12 gap-5">
        <section className="@min-[860px]:col-span-7 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden flex flex-col">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)] flex items-center gap-1.5">
              <Calendar size={15} className="text-[var(--accent)]" />
              近 12 个月修改趋势
            </h3>
            <span className="text-[11.5px] text-[var(--ink-muted)]">点击月份筛选当月档案</span>
          </div>
          <div className="p-4 flex-1 flex flex-col justify-end">
            <div className="grid grid-cols-12 gap-1.5 items-end h-[180px] pt-4">
              {data.months.map((m, idx) => {
                const value = val(m)
                const hPct = value > 0 ? Math.max(6, Math.round((value / maxMonth) * 100)) : 0
                return (
                  <button
                    key={m.label}
                    type="button"
                    disabled={m.count === 0}
                    onClick={() => drill(m, 'mtime')}
                    title={`${m.label}：${formatBytes(m.bytes)} · ${m.count.toLocaleString()} 项`}
                    aria-label={`${m.label}，${formatBytes(m.bytes)}，${m.count} 项`}
                    className="group flex h-full flex-col items-center justify-end gap-1.5 rounded-md px-0.5 py-1 transition-colors hover:bg-[var(--bg-hover)]/60 disabled:opacity-45"
                  >
                    <div className="w-full flex-1 flex items-end justify-center">
                      <div
                        className="w-full max-w-[26px] rounded-t-md bg-[var(--accent)]/80 transition-all group-hover:bg-[var(--accent)]"
                        style={{ height: `${hPct}%`, minHeight: value > 0 ? '4px' : '2px', opacity: value > 0 ? 1 : 0.2 }}
                      />
                    </div>
                    <span className="font-mono-num text-[9.5px] @min-[520px]:text-[10px] leading-none text-[var(--ink-muted)] whitespace-nowrap">
                      <span className="hidden @min-[520px]:inline">{shortMonthLabel(m.label, idx, data.months)}</span>
                      <span className="@min-[520px]:hidden">{Number(m.label.split('-')[1])}</span>
                    </span>
                  </button>
                )
              })}
            </div>
          </div>
        </section>

        <section className="@min-[860px]:col-span-5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden">
          <div className="px-4 py-3 border-b border-[var(--border-subtle)] flex items-center justify-between">
            <h3 className="text-[13.5px] font-semibold text-[var(--ink-primary)] flex items-center gap-1.5">
              <Clock size={15} className="text-[var(--amber)]" />
              修改时间冷热分层
            </h3>
            <span className="text-[11.5px] text-[var(--ink-muted)]">识别陈年冷数据</span>
          </div>
          <div className="divide-y divide-[var(--border-subtle)]">
            {data.age.map((item) => (
              <button
                key={item.label}
                type="button"
                disabled={item.count === 0}
                onClick={() => drill(item, 'mtime')}
                className="w-full px-4 py-2.5 text-left transition-colors hover:bg-[var(--bg-hover)]/50 disabled:opacity-45"
              >
                <div className="flex items-center justify-between gap-2 text-[12.5px]">
                  <span className="font-medium text-[var(--ink-primary)]">{item.label}</span>
                  <span className="font-mono-num text-[12px] text-[var(--ink-secondary)]">
                    {fmtPrimary(item)}
                    <span className="ml-1.5 text-[11px] text-[var(--ink-muted)]">
                      ({fmtSecondary(item)})
                    </span>
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 w-full rounded-full bg-[var(--bg-canvas)] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[var(--amber)]/80"
                    style={{ width: barWidth(val(item), maxAge) }}
                  />
                </div>
              </button>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
