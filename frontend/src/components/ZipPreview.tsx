import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Archive, ChevronRight, CornerLeftUp, File, Folder, Lock, Search, X } from 'lucide-react'
import type { ZipPreviewData } from '../types'
import { formatBytes } from '../utils'

interface FileNode { id: number; path: string; name: string; parent: string; size: number; encrypted: boolean }
interface DirNode {
  path: string; name: string; parent: string; dirs: DirNode[]; files: FileNode[]
  fileCount: number; totalSize: number; encryptedCount: number; encrypted: boolean
}

const COLLATOR = new Intl.Collator('zh-CN', { numeric: true, sensitivity: 'base' })
const PAGE_SIZE = 200
const COMPACT_LIMIT = 6
const MINI_BTN = 'inline-flex items-center gap-1 rounded-md px-2 py-1 text-[12px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]'
const ROW_CLS = 'flex min-h-10 min-w-0 items-center gap-2.5 px-3 py-2'
const crumbCls = (cur: boolean) => 'rounded-md px-2 py-1 hover:bg-[var(--bg-hover)] ' + (cur ? 'font-semibold text-[var(--ink-primary)]' : 'text-[var(--ink-secondary)]')
const fmt = (n: number) => n.toLocaleString('zh-CN')

function buildTree(members: ZipPreviewData['members']) {
  const mkDir = (path: string, name: string, parent: string): DirNode =>
    ({ path, name, parent, dirs: [], files: [], fileCount: 0, totalSize: 0, encryptedCount: 0, encrypted: false })
  const dirMap = new Map<string, DirNode>([['', mkDir('', '', '')]])
  const allFiles: FileNode[] = []

  const ensureDir = (dirPath: string): DirNode => {
    const hit = dirMap.get(dirPath)
    if (hit) return hit
    const i = dirPath.lastIndexOf('/')
    const parentPath = i < 0 ? '' : dirPath.slice(0, i)
    const node = mkDir(dirPath, i < 0 ? dirPath : dirPath.slice(i + 1), parentPath)
    dirMap.set(dirPath, node)
    ensureDir(parentPath).dirs.push(node)
    return node
  }

  members.forEach((m, id) => {
    const clean = m.path.split('/').filter(Boolean).join('/')
    if (!clean) return
    if (m.is_dir) {
      if (m.encrypted) ensureDir(clean).encrypted = true
      else ensureDir(clean)
      return
    }
    const i = clean.lastIndexOf('/')
    const parentPath = i < 0 ? '' : clean.slice(0, i)
    const parent = ensureDir(parentPath)
    const size = Math.max(0, Number(m.size) || 0)
    const encrypted = Boolean(m.encrypted)
    const file: FileNode = { id, path: clean, name: i < 0 ? clean : clean.slice(i + 1), parent: parentPath, size, encrypted }
    parent.files.push(file)
    allFiles.push(file)
    for (let cur: DirNode | undefined = parent; cur; cur = cur.path ? dirMap.get(cur.parent) : undefined) {
      cur.fileCount += 1; cur.totalSize += size
      if (encrypted) { cur.encryptedCount += 1; cur.encrypted = true }
    }
  })

  for (const dir of dirMap.values()) {
    dir.dirs.sort((a, b) => COLLATOR.compare(a.name, b.name))
    dir.files.sort((a, b) => COLLATOR.compare(a.name, b.name) || a.id - b.id)
  }
  const allDirs = Array.from(dirMap.values()).filter(d => d.path).sort((a, b) => COLLATOR.compare(a.path, b.path))
  const compactItems = [
    ...allFiles.map(f => ({ key: `f:${f.id}`, path: f.path, isDir: false, size: f.size, encrypted: f.encrypted })),
    ...allDirs.filter(d => !d.dirs.length && !d.files.length).map(d => ({ key: `d:${d.path}`, path: d.path, isDir: true, size: 0, encrypted: d.encrypted })),
  ]
  return { dirMap, allDirs, allFiles, compactItems }
}

const dirMeta = (d: DirNode) =>
  d.fileCount ? `${fmt(d.fileCount)} 个文件 · ${formatBytes(d.totalSize)}` : d.dirs.length ? `${fmt(d.dirs.length)} 个目录` : '空目录'

export function ZipPreview({ preview, compact }: { preview: ZipPreviewData; compact?: boolean }) {
  const [currentDir, setCurrentDir] = useState('')
  const [query, setQuery] = useState('')
  const [limit, setLimit] = useState(PAGE_SIZE)

  const tree = useMemo(() => buildTree(preview.members), [preview.members])
  const safeDir = tree.dirMap.has(currentDir) ? currentDir : ''
  const active = tree.dirMap.get(safeDir)!
  const segments = safeDir ? safeDir.split('/') : []
  const trimmed = query.trim()
  const isEmpty = !preview.truncated && preview.members.length === 0
  const list = useRef<HTMLDivElement>(null)
  const crumbs = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    if (crumbs.current) crumbs.current.scrollLeft = crumbs.current.scrollWidth
  }, [currentDir, Boolean(trimmed)])
  const [located, setLocated] = useState<number | null>(null)
  useLayoutEffect(() => {
    const region = list.current
    if (!region) return
    const row = region.querySelector<HTMLElement>('[data-located]')
    if (row) {
      row.focus({ preventScroll: true })
      row.scrollIntoView({ block: 'center' })
    } else {
      region.scrollTop = 0
    }
  }, [currentDir, trimmed, located])

  const matches = useMemo(() => {
    if (!trimmed) return null
    const terms = trimmed.toLowerCase().replaceAll('\\', '/').split(/\s+/)
    const hit = (p: string) => { const low = p.toLowerCase(); return terms.every(t => low.includes(t)) }
    return { dirs: tree.allDirs.filter(d => hit(d.path)), files: tree.allFiles.filter(f => hit(f.path)) }
  }, [trimmed, tree])

  const enterDir = (path: string, file?: FileNode) => {
    const parent = tree.dirMap.get(path)!
    const position = file ? parent.dirs.length + parent.files.indexOf(file) + 1 : 0
    setLimit(Math.max(PAGE_SIZE, Math.ceil(position / PAGE_SIZE) * PAGE_SIZE))
    setLocated(file?.id ?? null)
    setCurrentDir(path)
    setQuery('')
    list.current?.focus({ preventScroll: true })
  }
  const clearSearch = () => { setQuery(''); setLimit(PAGE_SIZE) }

  if (compact) {
    const sample = tree.compactItems.slice(0, COMPACT_LIMIT)
    const rest = Math.max(preview.file_count, tree.compactItems.length) - sample.length
    return (
      <div className="max-h-56 space-y-2.5 overflow-auto p-3">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12.5px] font-medium">
          <Archive size={15} className="shrink-0 text-[var(--ink-secondary)]" />
          <span>{fmt(preview.file_count)} 个文件</span>
          <span className="fx-sub">· 解压约 {formatBytes(preview.total_size)}</span>
          {preview.encrypted_count > 0 && (
            <span className="inline-flex items-center gap-1 rounded-md bg-[var(--amber-soft)] px-1.5 py-0.5 text-[11px] text-[var(--amber)]">
              <Lock size={11} />{fmt(preview.encrypted_count)} 加密
            </span>
          )}
        </div>
        {isEmpty ? <p className="fx-sub py-1">空压缩包，暂无文件或目录。</p> : (
          <>
            <ul className="space-y-1">
              {sample.map(item => (
                <li key={item.key} title={item.path} className="flex min-w-0 items-center gap-2 rounded-lg bg-[var(--bg-surface)] px-2 py-1 text-[12px]">
                  {item.isDir ? <Folder size={14} className="shrink-0 text-[var(--amber)]" /> : <File size={14} className="shrink-0 text-[var(--ink-secondary)]" />}
                  <span className="min-w-0 flex-1 truncate">{item.path}</span>
                  {item.encrypted && <Lock size={12} className="shrink-0 text-[var(--amber)]" aria-label="已加密" />}
                  <span className="fx-sub font-mono-num shrink-0 text-[11px]">{item.isDir ? '空目录' : formatBytes(item.size)}</span>
                </li>
              ))}
            </ul>
            {(rest > 0 || preview.truncated) && (
              <p className="fx-sub text-[11.5px]">
                {preview.truncated ? '快览仅包含部分条目。' : `另有 ${fmt(rest)} 项。`}点击「预览」浏览目录。
              </p>
            )}
          </>
        )}
      </div>
    )
  }

  const dirs = matches ? matches.dirs : active.dirs
  const files = matches ? matches.files : active.files
  const total = dirs.length + files.length
  const visibleDirs = dirs.slice(0, limit)
  const visibleFiles = files.slice(0, Math.max(0, limit - visibleDirs.length))
  const hiddenCount = total - visibleDirs.length - visibleFiles.length

  const renderLabel = (name: string, parent: string, bold: boolean, lockTip?: string) => (
    <div className="min-w-0 flex-1">
      <div className="flex min-w-0 items-center gap-1.5">
        <span className={'truncate text-[var(--ink-primary)]' + (bold ? ' font-medium' : '')}>{name}</span>
        {lockTip && (
          <span title={lockTip} className="inline-flex shrink-0 items-center gap-0.5 rounded bg-[var(--amber-soft)] px-1.5 py-0.5 text-[11px] text-[var(--amber)]">
            <Lock size={10} aria-label={lockTip} />{bold ? '' : '加密'}
          </span>
        )}
      </div>
      {matches && parent && <p className="fx-sub truncate text-[11.5px]">{parent}</p>}
    </div>
  )

  return (
    <>
      <div className="fx-toolbar">
        <div className="flex min-w-0 flex-wrap items-center gap-x-2.5 gap-y-1 text-[12.5px]">
          <span className="inline-flex items-center gap-1.5 font-medium text-[var(--ink-primary)]">
            <Archive size={15} className="shrink-0 text-[var(--ink-secondary)]" />{fmt(preview.file_count)} 个文件
          </span>
          <span className="fx-sub">解压后 {formatBytes(preview.total_size)}</span>
          {preview.encrypted_count > 0 && (
            <span title="包含加密文件，仅展示目录元数据" className="inline-flex items-center gap-1 rounded-md bg-[var(--amber-soft)] px-2 py-0.5 text-[11.5px] font-medium text-[var(--amber)]">
              <Lock size={12} />含 {fmt(preview.encrypted_count)} 个加密文件
            </span>
          )}
        </div>
        {preview.members.length > 0 && (
          <div className="relative flex w-full items-center sm:ml-auto sm:w-64">
            <Search size={14} aria-hidden className="pointer-events-none absolute left-2.5 text-[var(--ink-muted)]" />
            <input type="text" role="searchbox" data-zip-search aria-keyshortcuts="Control+f Meta+f" maxLength={256} value={query} aria-label="搜索压缩包内文件或路径"
              placeholder={preview.truncated ? '在已列出条目中搜索…' : '搜索名称或路径…'}
              className="fx-field w-full px-8! py-1.5! text-[12.5px]"
              onChange={e => { setLocated(null); setQuery(e.target.value); setLimit(PAGE_SIZE) }}
              onKeyDown={e => { if (e.key === 'Escape' && !e.nativeEvent.isComposing && query) { e.preventDefault(); e.stopPropagation(); clearSearch() } }} />
            {query && (
              <button type="button" aria-label="清空搜索" title="清空搜索 (Esc)" onClick={clearSearch}
                className="absolute right-1 grid size-6 place-items-center rounded text-[var(--ink-muted)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"><X size={13} /></button>
            )}
          </div>
        )}
      </div>

      {preview.truncated && (
        <div role="status" className="border-b border-[var(--border-subtle)] bg-[var(--amber-soft)] px-4 py-1.5 text-[12px] text-[var(--amber)]">
          目录未完整显示。搜索和文件夹统计仅涵盖已列出的 {fmt(preview.members.length)} 条记录。
        </div>
      )}

      {!isEmpty && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-1.5 sm:px-4">
          {matches ? (
            <>
              <span className="fx-sub" role="status">找到 {fmt(total)} 项</span>
              <button type="button" onClick={clearSearch} className={MINI_BTN}><X size={13} />返回目录</button>
            </>
          ) : (
            <>
              <nav ref={crumbs} aria-label="压缩包目录路径" className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto whitespace-nowrap text-[12.5px]">
                <button type="button" onClick={() => enterDir('')} aria-current={!safeDir ? 'location' : undefined} className={crumbCls(!safeDir)}>根目录</button>
                {segments.map((seg, idx) => {
                  const target = segments.slice(0, idx + 1).join('/')
                  return (
                    <span key={target} className="inline-flex shrink-0 items-center gap-0.5">
                      <ChevronRight size={13} aria-hidden className="shrink-0 text-[var(--ink-muted)]" />
                      <button type="button" title={target} onClick={() => enterDir(target)} aria-current={idx === segments.length - 1 ? 'location' : undefined}
                        className={'max-w-[160px] truncate sm:max-w-[220px] ' + crumbCls(idx === segments.length - 1)}>{seg}</button>
                    </span>
                  )
                })}
              </nav>
              {safeDir && <button type="button" onClick={() => enterDir(active.parent)} className={MINI_BTN}><CornerLeftUp size={13} />上一级</button>}
            </>
          )}
        </div>
      )}

      <div ref={list} tabIndex={0} role="region" aria-label="压缩包目录内容" className="fx-scroll p-3 sm:px-5 sm:py-4">
        {isEmpty || total === 0 ? (
          <div className="flex h-full min-h-44 flex-col items-center justify-center gap-2 text-center">
            {isEmpty ? (
              <><Archive size={28} className="text-[var(--ink-muted)]" /><p className="font-medium">空压缩包</p><p className="fx-sub">此 ZIP 归档中没有包含任何文件或目录。</p></>
            ) : matches ? (
              <>
                <Search size={24} className="text-[var(--ink-muted)]" /><p className="max-w-full truncate font-medium">未找到匹配「{trimmed}」的条目</p>
                <p className="fx-sub max-w-sm">{preview.truncated ? `仅在已列出的 ${fmt(preview.members.length)} 条记录中搜索，未列出条目不在范围内。` : '请尝试更换文件名或路径关键词。'}</p>
                <button type="button" className="fx-btn fx-outline mt-1" onClick={clearSearch}>清空搜索</button>
              </>
            ) : (
              <>
                <Folder size={24} className="text-[var(--ink-muted)]" /><p className="font-medium">{preview.members.length === 0 ? '暂无可展示的目录条目' : '此目录为空'}</p>
                {safeDir && <button type="button" className="fx-btn fx-outline mt-1" onClick={() => enterDir(active.parent)}><CornerLeftUp size={14} />返回上一级</button>}
              </>
            )}
          </div>
        ) : (
          <div className="mx-auto max-w-4xl space-y-2">
            <ul className="divide-y divide-[var(--border-subtle)] overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
              {visibleDirs.map(dir => (
                <li key={`d:${dir.path}`}>
                  <button type="button" title={dir.path} onClick={() => enterDir(dir.path)} className={ROW_CLS + ' w-full text-left transition-colors hover:bg-[var(--bg-hover)]'}>
                    <Folder size={16} className="shrink-0 text-[var(--amber)]" />
                    {renderLabel(dir.name, dir.parent, true, dir.encrypted ? (dir.encryptedCount ? `含 ${fmt(dir.encryptedCount)} 个加密文件` : '已加密') : undefined)}
                    <span className="fx-sub font-mono-num shrink-0 text-[11.5px]">{dirMeta(dir)}</span>
                    <ChevronRight size={15} aria-hidden className="shrink-0 text-[var(--ink-muted)]" />
                  </button>
                </li>
              ))}
              {visibleFiles.map(file => (
                <li key={`f:${file.id}`} title={file.path} data-located={located === file.id || undefined}
                  tabIndex={located === file.id ? -1 : undefined}
                  className={ROW_CLS + ' data-located:bg-[var(--accent-soft)]'}>
                  <File size={16} className="shrink-0 text-[var(--ink-secondary)]" />
                  {renderLabel(file.name, file.parent, false, file.encrypted ? '已加密' : undefined)}
                  <span className="fx-sub font-mono-num shrink-0 text-[12px]">{formatBytes(file.size)}</span>
                  {matches && (
                    <button type="button" onClick={() => enterDir(file.parent, file)}
                      aria-label={'在包内定位 ' + file.path} title="转到所在目录"
                      className="fx-btn fx-outline text-[var(--accent)]">
                      <Folder size={14} /><span className="hidden sm:inline">所在目录</span>
                    </button>
                  )}
                </li>
              ))}
            </ul>
            {hiddenCount > 0 && (
              <div className="flex justify-center pt-1">
                <button type="button" className="fx-btn fx-outline" onClick={() => setLimit(n => n + PAGE_SIZE)}>显示更多（还有 {fmt(hiddenCount)} 项）</button>
              </div>
            )}
          </div>
        )}
      </div>
    </>
  )
}
