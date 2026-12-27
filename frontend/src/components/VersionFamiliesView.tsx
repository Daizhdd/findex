import { useEffect, useRef, useState } from 'react'
import { ArrowLeftRight, Check, ChevronDown, Files, History, Layers, Search, Star, Tag, X } from 'lucide-react'
import { request, type BatchReceipt } from '../api'
import type { EntryItem, OverviewData } from '../types'
import { formatBytes, formatDateTime } from '../utils'
import { Dialog } from './Dialog'
import './versionFamilies.css'

const endpoint = '/api/version-families'
const pageSize = 12
type Member = Pick<EntryItem, 'id' | 'name' | 'mount_name' | 'rel_path' | 'size' | 'mtime' | 'starred' | 'note' | 'tags'>
type Version = Member & { is_latest: boolean; same_fingerprint_as_latest: boolean }
type Family = { stem: string; ext: string; count: number; history_bytes: number; latest_id: number; members: Version[] }
type Report = { total: number; total_files: number; history_bytes: number; items: Family[] }
type Props = { data: OverviewData; revision: string; onMarked: (result: BatchReceipt) => void }
type Diff = {
  left: Member & { path: string }; right: Member & { path: string }
  kind: 'metadata' | 'text'; reason?: string; size_delta: number; mtime_delta: number
  insertions: number; deletions: number; truncated: boolean
  lines: { kind: 'equal' | 'insert' | 'delete'; left_line: number | null; right_line: number | null; text: string }[]
}
type Mark = { latest_id: number; star_latest: boolean; latest_tag: string | null; archive_tag: string | null }
const defaults = (f: Family): Mark => ({
  latest_id: f.latest_id, star_latest: true, latest_tag: '当前版本', archive_tag: '历史版本',
})

function Annotations({ item }: { item: Member }) {
  return <>
    {item.tags.map(t => <span className="vf-tag" key={t.id}>{t.name}</span>)}
    {item.note && <p className="vf-note">备注　{item.note}</p>}
  </>
}

function timeDelta(seconds: number) {
  if (!seconds) return '修改时间相同'
  const duration = Math.abs(seconds)
  const [amount, unit] = duration >= 86400 ? [duration / 86400, '天'] :
    duration >= 3600 ? [duration / 3600, '小时'] : duration >= 60 ? [duration / 60, '分钟'] : [duration, '秒']
  return (seconds > 0 ? '晚 ' : '早 ') + amount.toLocaleString(undefined, { maximumFractionDigits: 2 }) + ' ' + unit
}

function Comparison({ ids, close }: { ids: number[]; close: () => void }) {
  const [reverse, setReverse] = useState(false)
  const [onlyChanges, setOnlyChanges] = useState(false)
  const [diff, setDiff] = useState<Diff>()
  const [error, setError] = useState('')
  const [a, b] = reverse ? [ids[1], ids[0]] : ids
  useEffect(() => {
    const controller = new AbortController()
    setDiff(undefined)
    setError('')
    request<Diff>(endpoint + '/diff?left_id=' + a + '&right_id=' + b, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setDiff(value) })
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [a, b])
  return <Dialog kind="diff" label="只读对比" onClose={close}>
    <header className="fx-header">
      <h2>只读对比</h2>
      <button className="fx-btn ml-auto" onClick={() => setReverse(!reverse)}><ArrowLeftRight size={15} />交换顺序</button>
      <button className="fx-btn fx-icon" aria-label="关闭对比" onClick={close}><X size={18} /></button>
    </header>
    <div className="fx-scroll">
      {error ? <p role="alert" className="fx-error">{error}</p> : !diff ? <p role="status" className="p-6">正在提取只读快览…</p> : <>
        <div className="vf-meta">
          {[diff.left, diff.right].map((item, i) => <section key={item.id}>
            <strong>{i ? 'B' : 'A'}　{item.name}</strong>
            {item.starred && <Star size={14} className="inline ml-2 text-[var(--amber)]" fill="currentColor" aria-label="已星标" />}
            <p>{formatDateTime(item.mtime)} · {formatBytes(item.size)}</p>
            <p>{item.path}</p>
            <Annotations item={item} />
          </section>)}
        </div>
        <div className="vf-delta">
          <span>B 相比 A　{diff.size_delta > 0 ? '+' : diff.size_delta < 0 ? '−' : ''}{formatBytes(Math.abs(diff.size_delta))}
            {' · '}{timeDelta(diff.mtime_delta)}</span>
          {diff.kind === 'text' && <>
            <span className="text-[var(--forest)]">+ {diff.insertions} 行</span>
            <span className="text-[var(--crimson)]">− {diff.deletions} 行</span>
            <label><input type="checkbox" checked={onlyChanges} onChange={e => setOnlyChanges(e.target.checked)} /> 只看变化</label>
          </>}
        </div>
        {diff.truncated && <p className="vf-warning">仅对比可提取片段，每侧最多 400 行，统计不含截断部分。</p>}
        {diff.reason ? <p className="p-5 fx-sub">{diff.reason}</p> : <>
          {!diff.insertions && !diff.deletions && <p className="p-4 fx-sub">可见正文未发现行级变化。</p>}
          <div className="vf-lines">
            {diff.lines.map((line, i) => onlyChanges && line.kind === 'equal' ? null :
              <div key={i} className={'vf-line vf-' + line.kind}>
                <span>{line.left_line}</span><span>{line.right_line}</span>
                <b>{line.kind === 'insert' ? '+' : line.kind === 'delete' ? '−' : ' '}</b>
                <code>{line.text}</code>
              </div>)}
          </div>
        </>}
      </>}
    </div>
    <footer className="fx-footer fx-sub">对比快览中的文字和表格值，忽略排版、图片和换行符格式。原文件保持不变。</footer>
  </Dialog>
}

function MarkDialog({ family, busy, error, close, submit }: {
  family: Family; busy: boolean; error: string; close: () => void; submit: (options: Mark) => void
}) {
  const [choice, setChoice] = useState(defaults(family))
  const [current, setCurrent] = useState('当前版本')
  const [history, setHistory] = useState('历史版本')
  const conflict = current.trim() && current.trim() === history.trim()
  return <Dialog kind="form" label="自定义版本标记" onClose={close} locked={busy}>
    <header className="fx-header"><h2>自定义版本标记</h2>
      <button className="fx-btn fx-icon" disabled={busy} onClick={close} aria-label="关闭标记设置"><X size={17} /></button>
    </header>
    <fieldset className="fx-scroll vf-options" disabled={busy}>
      <label>指定当前版本<select className="fx-field" value={choice.latest_id}
        onChange={e => setChoice({ ...choice, latest_id: Number(e.target.value) })}>
        {family.members.map(m => <option key={m.id} value={m.id}>{m.name} · {m.mount_name} / {m.rel_path}</option>)}
      </select></label>
      <label><input type="checkbox" checked={choice.star_latest}
        onChange={e => setChoice({ ...choice, star_latest: e.target.checked })} /> 为当前版本加星标</label>
      <label>当前版本标签<input className="fx-field" maxLength={40} value={current} onChange={e => setCurrent(e.target.value)} /></label>
      <label>其余 {family.count - 1} 份的历史标签<input className="fx-field" maxLength={40} value={history} onChange={e => setHistory(e.target.value)} /></label>
      <p className="fx-sub">留空可跳过标签。只追加标记，保留已有标签和星标，60 秒内可撤销。</p>
      {(error || conflict) && <p className="fx-error" role="alert">{error || '请为当前与历史版本指定不同标签'}</p>}
    </fieldset>
    <footer className="fx-footer"><button className="fx-btn" onClick={close} disabled={busy}>取消</button>
      <button className="fx-btn fx-main" disabled={busy || !!conflict || (!current.trim() && !history.trim() && !choice.star_latest)}
        onClick={() => submit({ ...choice, latest_tag: current.trim() || null, archive_tag: history.trim() || null })}>
        {busy ? '正在标记…' : '确认标记'}
      </button>
    </footer>
  </Dialog>
}

function FamilyCard({ family, onMarked }: { family: Family; onMarked: Props['onMarked'] }) {
  const [checked, setChecked] = useState<number[]>([])
  const [compare, setCompare] = useState<number[]>()
  const [custom, setCustom] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const selected = family.members.filter(m => checked.includes(m.id)).map(m => m.id)
  const available = expanded ? family.members : family.members.slice(0, 5)
  async function mark(options: Mark) {
    setBusy(true)
    setError('')
    const archive_ids = family.members.map(m => m.id).filter(id => id !== options.latest_id)
    const expected = family.members.map(({ id, mtime, size }) => ({ id, mtime, size }))
    try {
      const result = await request<BatchReceipt>(endpoint + '/mark', {
        method: 'POST', body: JSON.stringify({ ...options, archive_ids, expected }),
      })
      setCustom(false)
      onMarked(result)
    } catch (e) {
      setError(e instanceof Error ? e.message : '标记失败，请重试')
    } finally { setBusy(false) }
  }
  return <article className="vf-card" aria-label={family.stem + family.ext}>
    <header>
      <div className="vf-title">
        <h2>{family.stem}<span>{family.ext}</span></h2>
        <p>{family.count} 个版本　历史占用 {formatBytes(family.history_bytes)}</p>
      </div>
      <div className="vf-actions">
        <button className="fx-btn fx-outline" disabled={selected.length !== 2} onClick={() => setCompare(selected.reverse())}>
          <ArrowLeftRight size={15} />只读对比 ({selected.length}/2)
        </button>
        <div className="vf-split">
          <button className="fx-btn fx-main" disabled={busy || family.count > 5000}
            title="推荐版加星并标记为当前版本，其余标记为历史版本" onClick={() => mark(defaults(family))}>
            <Tag size={14} />一键标记
          </button>
          <button className="fx-btn fx-main fx-icon" disabled={busy || family.count > 5000} aria-label="自定义版本标记"
            title="选择当前版本并自定义标签" onClick={() => { setError(''); setCustom(true) }}><ChevronDown size={15} /></button>
        </div>
      </div>
    </header>
    {available.map(m => <label className="vf-member" key={m.id} data-current={m.is_latest}>
      <input type="checkbox" aria-label={'选择 ' + m.name} checked={selected.includes(m.id)}
        disabled={selected.length === 2 && !selected.includes(m.id)}
        onChange={e => setChecked(e.target.checked ? [...selected, m.id] : selected.filter(id => id !== m.id))} />
      <span className="vf-dot" />
      <div className="vf-file">
        <div><strong>{m.name}</strong>
          {!!m.starred && <Star size={13} fill="currentColor" aria-label="已星标" className="text-[var(--amber)]" />}
          {m.is_latest ? <span className="vf-latest"><Check size={12} />推荐最新版</span>
            : m.same_fingerprint_as_latest && <span className="vf-tag" title="大小和首尾快速指纹相同，不能证明全文相同">与推荐版指纹一致</span>}
        </div>
        <p>{m.mount_name} / {m.rel_path}</p>
        <Annotations item={m} />
      </div>
      <div className="vf-time"><time>{formatDateTime(m.mtime)}</time><span>{formatBytes(m.size)}</span></div>
    </label>)}
    {family.count > 5 && <button className="fx-btn ml-3" onClick={() => setExpanded(!expanded)}>
      {expanded ? '收起时间线' : '查看其余 ' + (family.count - 5) + ' 个版本'}
    </button>}
    {family.count > 5000 && <p className="vf-warning">超过 5,000 份，请按挂载目录缩小范围后再标记。</p>}
    {error && !custom && <p className="fx-error" role="alert">{error}</p>}
    {compare && <Comparison ids={compare} close={() => setCompare(undefined)} />}
    {custom && <MarkDialog family={family} busy={busy} error={error} close={() => { setCustom(false); setError('') }} submit={mark} />}
  </article>
}

export default function VersionFamiliesView({ data, revision, onMarked }: Props) {
  const [filters, setFilters] = useState({ q: '', mount_id: '', category: '', sort: 'bytes' })
  const [page, setPage] = useState(0)
  const [report, setReport] = useState<Report>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const top = useRef<HTMLDivElement>(null)
  function change(patch: Partial<typeof filters>) {
    setPage(0)
    setFilters({ ...filters, ...patch })
  }
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    const params = new URLSearchParams({ ...filters, offset: String(page * pageSize), limit: String(pageSize) })
    if (!filters.mount_id) params.delete('mount_id')
    const timer = setTimeout(() => {
      request<Report>(endpoint + '?' + params, { signal: controller.signal })
        .then(value => {
          if (controller.signal.aborted) return
          if (page && !value.items.length) setPage(0)
          else setReport(value)
        })
        .catch(e => { if (!controller.signal.aborted) setError(e.message) })
        .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    }, filters.q ? 240 : 70)
    return () => { clearTimeout(timer); controller.abort() }
  }, [filters, page, revision])
  const pages = Math.ceil((report?.total ?? 0) / pageSize)
  function turn(next: number) {
    setPage(next)
    top.current?.scrollIntoView({ block: 'start' })
  }
  return <div ref={top} className="vf" aria-busy={loading}>
    <div className="vf-stats">
      <div><Layers size={18} />版本家族<b>{report?.total.toLocaleString() ?? '—'}</b></div>
      <div><Files size={18} />涉及档案<b>{report?.total_files.toLocaleString() ?? '—'}</b></div>
      <div><History size={18} />历史占用<b>{report ? formatBytes(report.history_bytes) : '—'}</b></div>
    </div>
    <div className="vf-filters">
      <label className="fx-field"><Search size={15} /><input type="search" aria-label="搜索版本家族" maxLength={1024}
        placeholder="搜索家族、文件名或路径" value={filters.q} onChange={e => change({ q: e.target.value })} /></label>
      <select className="fx-field" aria-label="挂载目录" value={filters.mount_id} onChange={e => change({ mount_id: e.target.value })}>
        <option value="">全部目录</option>
        {data.mounts.filter(m => m.enabled).map(m => <option key={m.id} value={m.id}>{m.name}</option>)}
      </select>
      <select className="fx-field" aria-label="分类" value={filters.category} onChange={e => change({ category: e.target.value })}>
        <option value="">全部分类</option>
        {Object.entries(data.category_meta).filter(([k]) => k !== 'project').map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
      </select>
      <select className="fx-field" aria-label="家族排序" value={filters.sort} onChange={e => change({ sort: e.target.value })}>
        <option value="bytes">历史占用优先</option><option value="count">版本最多优先</option><option value="latest">最近修改优先</option>
      </select>
    </div>
    <p className="vf-hint">勾选两份档案对比。一键标记会给推荐版加星和「当前版本」标签，其余追加「历史版本」。保留原标记，原文件不变。</p>
    {error ? <div className="fx-error" role="alert">{error} <button className="fx-btn" onClick={() => setFilters({ ...filters })}>重试</button></div>
      : !report ? <p role="status">正在汇总本地索引…</p>
      : !report.total ? <div className="vf-empty">
        <History size={32} /><h2>{loading ? '正在筛选…' : '没有匹配的版本家族'}</h2>
        <p>例如「合同_初稿.docx」与「合同_定稿.docx」会归在一起。这里只分析已启用目录里的单文件。</p>
        {(filters.q || filters.mount_id || filters.category) && <button className="fx-btn fx-outline" onClick={() => change({ q: '', mount_id: '', category: '' })}>清除筛选</button>}
      </div>
      : <fieldset disabled={loading} className="vf-results">
        {report.items.map(f => <FamilyCard key={JSON.stringify([f.stem, f.ext, f.latest_id])} family={f} onMarked={onMarked} />)}
        {pages > 1 && <footer><button className="fx-btn fx-outline" disabled={!page} onClick={() => turn(page - 1)}>上一页</button>
          <span>{page + 1} / {pages}</span>
          <button className="fx-btn fx-outline" disabled={page + 1 >= pages} onClick={() => turn(page + 1)}>下一页</button></footer>}
      </fieldset>}
  </div>
}
