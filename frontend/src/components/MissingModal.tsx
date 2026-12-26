import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Check,
  Copy,
  FileSearch,
  FileQuestion,
  Loader2,
  Search,
  Star,
  X,
} from 'lucide-react'
import { request, type BatchReceipt } from '../api'
import { formatBytes, formatDateTime } from '../utils'
import type { MountItem } from '../types'
import { Dialog } from './Dialog'
import './missingRecords.css'

interface RecordItem {
  id: number
  path: string
  rel_path: string
  name: string
  mount_name: string
  mtime: number
  size: number
  missing_since: number | null
  is_project: boolean
  note: string
  tags: string[]
  starred: boolean
}
type Page = { items: RecordItem[]; total: number }
type Preview = {
  token: string | null
  path: string
  note: string
  star: boolean
  tags: string[]
  large: boolean
  conflict: boolean
  target: number
}
type Props = {
  mounts: MountItem[]
  initialId?: number
  onClose: () => void
  onDone: (path: string, receipt?: BatchReceipt) => void
}

function RecordInfo({ entry }: { entry: RecordItem }) {
  return (
    <div className="mr-item">
      <b>
        {!!entry.starred && <Star size={13} fill="currentColor" />}
        {entry.name}
      </b>
      <small title={entry.path}>
        {entry.mount_name} / {entry.rel_path}
      </small>
      <small>
        {formatBytes(entry.size)} ·{' '}
        {entry.missing_since
          ? '失联于 ' + formatDateTime(entry.missing_since)
          : '修改于 ' + formatDateTime(entry.mtime)}
      </small>
      {!!entry.tags.length && (
        <div className="mr-tags">
          {entry.tags.map((t) => (
            <span key={t}>{t}</span>
          ))}
        </div>
      )}
      {entry.note && <p>{entry.note}</p>}
    </div>
  )
}
export function MissingModal({ mounts, initialId, onClose, onDone }: Props) {
  const [mid, setMid] = useState(initialId ?? 0)
  const [q, setQ] = useState('')
  const [marked, setMarked] = useState(false)
  const [offset, setOffset] = useState(0)
  const [source, select] = useState<RecordItem>()
  const [next, setNext] = useState(0)
  const [page, setPage] = useState<Page>()
  const [preview, setPreview] = useState<Preview>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [copy, setCopy] = useState('')
  const [retry, setRetry] = useState(0)
  const currentOffset = source ? next : offset
  const pageSize = source ? 10 : 40
  const params = new URLSearchParams({ q, marked: String(marked), offset: String(offset) })
  if (mid) params.set('mount_id', String(mid))
  const path = source
    ? '/api/missing/' + source.id + '/candidates?offset=' + next
    : '/api/missing?' + params.toString()
  useEffect(() => {
    const ctrl = new AbortController()
    setError('')
    setPage(undefined)
    setCopy('')
    const t = setTimeout(
      () => {
        request<Page>(path, { signal: ctrl.signal })
          .then((result) => {
            if (!ctrl.signal.aborted) setPage(result)
          })
          .catch((e) => {
            if (!ctrl.signal.aborted) setError(e.message)
          })
      },
      source ? 0 : 160,
    )
    return () => {
      clearTimeout(t)
      ctrl.abort()
    }
  }, [path, retry])
  async function recover(id: number, token?: string) {
    if (!source) return
    setBusy(true)
    setError('')
    try {
      const init = { method: 'POST', body: JSON.stringify({ target: id, token }) }
      const base = '/api/missing/' + source.id
      if (token) {
        const res = await request<BatchReceipt & { target_path: string }>(base + '/apply', init)
        onDone(res.target_path, res)
      } else {
        const result = await request<Omit<Preview, 'target'>>(base + '/preview', init)
        setPreview({ ...result, target: id })
      }
    } catch (e) {
      setPreview(undefined)
      setError(e instanceof Error ? e.message : '读取记录失败')
    } finally {
      setBusy(false)
    }
  }
  async function copyPath() {
    try {
      await navigator.clipboard.writeText(source!.path)
      setCopy('已复制')
    } catch {
      setCopy('复制失败，请手动选择路径')
    }
  }
  function back() {
    setError('')
    if (preview) setPreview(undefined)
    else {
      select(undefined)
      setNext(0)
    }
  }
  function changePage(delta: number) {
    const n = Math.max(0, currentOffset + delta * pageSize)
    if (source) setNext(n)
    else setOffset(n)
  }
  const hasRecords = !!source && !!(source.note || source.starred || source.tags.length)
  return (
    <Dialog kind="missing" label="失联档案" locked={busy} onClose={onClose}>
      <header className="fx-header">
        <h2 className="flex items-center gap-2">
          {source ? (
            <button aria-label="返回" className="fx-btn fx-icon" disabled={busy} onClick={back}>
              <ArrowLeft size={17} />
            </button>
          ) : (
            <FileQuestion size={18} />
          )}
          {preview ? '核对整理记录' : source ? '查找可能的副本' : '失联档案'}
        </h2>
        <button className="fx-btn fx-icon" onClick={onClose} disabled={busy} aria-label="关闭失联档案">
          <X size={17} />
        </button>
      </header>
      {!source && (
        <div className="mr-filters">
          <label>
            <Search size={15} />
            <input
              placeholder="查找旧路径、备注或标签"
              maxLength={200}
              aria-label="搜索失联档案"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setOffset(0)
              }}
            />
          </label>
          <select
            className="fx-field"
            aria-label="失联档案目录"
            value={mid}
            onChange={(e) => {
              setMid(Number(e.target.value))
              setOffset(0)
            }}
          >
            <option value={0}>全部目录</option>
            {mounts
              .filter((m) => m.enabled)
              .map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
          </select>
          <label>
            <input
              type="checkbox"
              checked={marked}
              onChange={(e) => {
                setMarked(e.target.checked)
                setOffset(0)
              }}
            />
            仅看有标记
          </label>
        </div>
      )}
      <div className="fx-scroll mr-content" key={path + (preview ? 'plan' : '')}>
        {!source ? (
          <div className="mr-tip">
            这些档案在最近一次完整同步中未再收录，可能被移走、改名或被扫描规则忽略。原路径恢复后重新同步即可找回。移除挂载会清除相关记录。
          </div>
        ) : (
          <div className="mr-origin">
            <div className="mr-line">
              <strong>原记录</strong>
              <button className="fx-btn" onClick={copyPath}>
                <Copy size={13} />
                {copy || '复制旧路径'}
              </button>
            </div>
            <RecordInfo entry={source} />
            <small className="select-text">{source.path}</small>
          </div>
        )}
        {preview ? (
          <>
            <h3>将补充到</h3>
            <div className="mr-target">{preview.path}</div>
            {preview.large && (
              <div className="mr-tip">
                大文件仅核对大小、修改时间和首尾快速指纹，未逐字节比较。请确认目标文件正确。
              </div>
            )}
            {preview.conflict && <div className="mr-tip">两份备注不同，将保留目标文件已有的备注。</div>}
            {preview.token ? (
              <div className="mr-plan">
                {preview.star && <p>添加星标</p>}
                {!!preview.tags.length && <p>追加标签 · {preview.tags.join('、')}</p>}
                {preview.note && <p>补充备注 · {preview.note}</p>}
              </div>
            ) : (
              <div className="mr-tip">目标已有对应记录，无需修改。</div>
            )}
            <p className="fx-sub">
              仅补充选定文件的索引信息。保留失联记录，不修改原文件。60 秒内可用 Ctrl + Z 撤销。
            </p>
          </>
        ) : (
          <>
            {source && (
              <>
                <h3>可能的副本 · {page?.total ?? '…'}</h3>
                <p className="fx-sub">
                  {source.is_project || !source.size
                    ? '折叠工程和空文件缺少可用于查找副本的指纹。'
                    : '按索引大小与快速指纹匹配。超过 64 KiB 时还需修改时间一致。请核对文件路径。'}
                </p>
              </>
            )}
            {!page && !error && (
              <div className="mr-empty" role="status">
                <Loader2 size={18} className="animate-spin" />
                正在查找…
              </div>
            )}
            {page && !page.items.length && (
              <div className="mr-empty">
                <FileSearch size={30} />
                {source
                  ? '未找到匹配的副本，请先同步相关目录。'
                  : marked || q
                    ? '当前筛选没有结果'
                    : '此范围没有失联档案'}
              </div>
            )}
            {page?.items.map((item) => (
              <article key={item.id} className="mr-line mr-record">
                <RecordInfo entry={item} />
                {!source ? (
                  <button className="fx-btn fx-outline" disabled={busy} onClick={() => select(item)}>
                    查看记录
                    <ChevronRight size={13} />
                  </button>
                ) : (
                  <div className="mr-actions">
                    <button className="fx-btn" disabled={busy} onClick={() => onDone(item.path)}>
                      查看档案
                    </button>
                    {hasRecords && (
                      <button className="fx-btn fx-outline" disabled={busy} onClick={() => recover(item.id)}>
                        核对并补充
                      </button>
                    )}
                  </div>
                )}
              </article>
            ))}
          </>
        )}
        {error && (
          <div className="fx-error" role="alert">
            {error}{' '}
            {!page && (
              <button className="underline" onClick={() => setRetry((r) => r + 1)}>
                重试
              </button>
            )}
          </div>
        )}
      </div>
      <footer className="fx-footer">
        {preview ? (
          <>
            <button className="fx-btn" disabled={busy} onClick={back}>
              返回副本列表
            </button>
            <button
              disabled={!preview.token || busy}
              className="fx-btn fx-main"
              onClick={() => recover(preview.target, preview.token!)}
            >
              <Check size={15} />
              确认补充
            </button>
          </>
        ) : (
          <>
            <span className="fx-sub">
              {page?.total
                ? currentOffset +
                  1 +
                  '–' +
                  (currentOffset + page.items.length) +
                  ' / ' +
                  page.total.toLocaleString() +
                  ' 项'
                : '共 0 项'}
            </span>
            <div className="flex items-center gap-2">
              {busy && <Loader2 size={15} className="animate-spin" />}
              <button
                aria-label="上一页"
                className="fx-btn fx-outline"
                disabled={!currentOffset || busy || !page}
                onClick={() => changePage(-1)}
              >
                <ChevronLeft size={16} />
              </button>
              <button
                aria-label="下一页"
                className="fx-btn fx-outline"
                disabled={!page || currentOffset + pageSize >= page.total || busy}
                onClick={() => changePage(1)}
              >
                <ChevronRight size={16} />
              </button>
            </div>
          </>
        )}
      </footer>
    </Dialog>
  )
}
