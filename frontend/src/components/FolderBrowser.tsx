import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, ChevronRight, Folder, HardDrive, LoaderCircle } from 'lucide-react'
import { entryScope, request } from '../api'
import type { NavSection } from '../types'
import { formatBytes } from '../utils'
import type { EntryFilters } from './entryFiltersModel'

type MountNav = Extract<NavSection, { type: 'mount' }>
type Crumb = { name: string; rel_path: string }
type Totals = { count: number; bytes: number; direct_count: number; subfolder_count: number }
type Summary = Totals & {
  breadcrumbs: Crumb[]
  direct_bytes: number
  folders: (Crumb & Totals)[]
}

type Props = {
  nav: MountNav
  search: string
  filters: EntryFilters
  revision: string
  onNavigate: (next: MountNav) => void
}

export default function FolderBrowser({ nav, search, filters, revision, onNavigate }: Props) {
  const [result, setResult] = useState<{ body: string; data: Summary }>()
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [limit, setLimit] = useState(6)
  const trail = useRef<HTMLDivElement>(null)
  const recursive = nav.folderRecursive !== false
  // Counts include descendants in both modes. Changing the list depth or sort needs no fresh summary.
  const { mount_id, ...scope } = entryScope(nav, search, filters)
  const body = JSON.stringify({ ...scope, folder_recursive: true })
  const data = result?.body === body ? result.data : undefined

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setError('')
    request<Summary>(`/api/mounts/${mount_id}/folders`, { method: 'POST', body, signal })
      .then(data => { if (!signal.aborted) setResult({ body, data }) })
      .catch(err => { if (!signal.aborted) setError(err instanceof Error ? err.message : '无法读取子目录') })
    return () => controller.abort()
  }, [body, mount_id, revision, retry])

  useLayoutEffect(() => {
    if (trail.current) trail.current.scrollLeft = trail.current.scrollWidth
  }, [data?.breadcrumbs.length])

  function open(folder: string) {
    if (folder !== (nav.folder ?? '')) onNavigate({ ...nav, folder })
  }

  if (error) return (
    <div role="alert" className="mb-4 break-all text-[13px] text-[var(--crimson)]">
      {error}
      <button className="ml-3 underline" onClick={() => setRetry(v => v + 1)}>重试</button>
      {nav.folder && <button className="ml-3 underline" onClick={() => open('')}>返回根目录</button>}
    </div>
  )

  const folders = data?.folders ?? []
  return (
    <section aria-label="目录导航" className="mb-4 min-w-0 border-b border-[var(--border-subtle)] pb-3 text-[13px]">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
        <nav aria-label="目录路径" className="flex min-w-0 flex-1 items-center gap-1 max-sm:basis-full">
          <button aria-label="挂载根目录" title={data?.breadcrumbs[0].name ?? '挂载根目录'}
            onClick={() => open('')} className="shell-icon shrink-0"><HardDrive size={16} /></button>
          <div ref={trail} className="flex min-w-0 items-center overflow-x-auto py-1">
            {data?.breadcrumbs.map((crumb, i) => {
              const current = i === data.breadcrumbs.length - 1
              return <div key={crumb.rel_path} className="flex shrink-0 items-center">
                {i > 0 && <ChevronRight size={13} className="text-[var(--ink-muted)]" />}
                <button className="max-w-[210px] truncate rounded-md px-1.5 py-1 text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] aria-current:font-semibold aria-current:text-[var(--ink-primary)]"
                  aria-current={current ? 'page' : undefined} title={crumb.rel_path || crumb.name}
                  onClick={() => open(crumb.rel_path)}>{crumb.name}</button>
              </div>
            })}
            {!data && <LoaderCircle aria-label="正在读取目录" size={15} className="animate-spin text-[var(--ink-muted)]" />}
          </div>
        </nav>
        <span className="text-[12px] tabular-nums text-[var(--ink-muted)]">
          {data && `${folders.length.toLocaleString()} 个子目录 · ${recursive ? '合计' : '本层'} ${formatBytes(recursive ? data.bytes : data.direct_bytes)}`}
        </span>
        <div className="flex shrink-0 rounded-[9px] bg-[var(--bg-hover)] p-[3px]" role="group" aria-label="档案范围">
          {[true, false].map(value => (
            <button key={String(value)} aria-pressed={recursive === value}
              className="rounded-[6px] px-2.5 py-1 text-[12px] text-[var(--ink-secondary)] aria-pressed:bg-[var(--bg-elevated)] aria-pressed:text-[var(--ink-primary)] aria-pressed:shadow-[var(--shadow-card)]"
              onClick={() => onNavigate({ ...nav, folderRecursive: value })}>
              {value ? '含子目录' : '仅当前层'}
            </button>
          ))}
        </div>
      </div>
      {folders.length > 0 && (
        <div className="mt-2 grid max-h-[192px] grid-cols-[repeat(auto-fill,minmax(min(100%,156px),1fr))] gap-2 overflow-y-auto py-1">
          {folders.slice(0, limit).map(item => (
            <button key={item.rel_path} onClick={() => open(item.rel_path)}
              title={item.name + ' · 本层 ' + item.direct_count + ' 项，' + item.subfolder_count + ' 个子目录'}
              className="flex min-w-0 items-center gap-2 rounded-[9px] border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 py-2 text-left transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--accent-soft)] focus-visible:-outline-offset-2">
              <Folder size={18} className="shrink-0 fill-[var(--amber-soft)] text-[var(--amber)]" />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{item.name}</span>
                <span className="block truncate text-[11.5px] text-[var(--ink-muted)] tabular-nums">
                  {item.count.toLocaleString()} 项 · {formatBytes(item.bytes)}
                </span>
              </span>
              <ChevronRight size={13} className="shrink-0 text-[var(--ink-muted)]" />
            </button>
          ))}
        </div>
      )}
      {folders.length > 6 && (
        <div className="mt-1 flex justify-center gap-4 text-[12px] text-[var(--ink-secondary)]">
          {limit < folders.length && <button className="flex items-center gap-1 hover:text-[var(--accent)]"
            onClick={() => setLimit(n => n + 60)}>更多子目录（余 {folders.length - limit}）<ChevronDown size={13} /></button>}
          {limit > 6 && <button className="hover:text-[var(--accent)]" onClick={() => setLimit(6)}>收起</button>}
        </div>
      )}
    </section>
  )
}
