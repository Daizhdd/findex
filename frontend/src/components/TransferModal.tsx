import { useRef, useState } from 'react'
import {
  ArchiveRestore,
  ArrowRight,
  Check,
  CheckCircle2,
  Download,
  FileUp,
  Folder,
  Loader2,
  NotebookPen,
  ShieldCheck,
  Star,
  Tags,
  X,
} from 'lucide-react'
import type { MountItem } from '../types'
import type { BatchReceipt } from '../api'
import { Dialog } from './Dialog'
import { formatBytes, formatDateTime } from '../utils'
import './transfer.css'

const tabs = [
  ['backup', '导出备份', Download],
  ['restore', '从备份恢复', FileUp],
  ['direct', '目录间迁移', ArrowRight],
] as const
const options = [
  ['stars', '星标', Star],
  ['notes', '备注', NotebookPen],
  ['tags', '已关联标签', Tags],
] as const
const groups = [
  ['all', '全部'],
  ['ready', '将补充'],
  ['conflict', '备注冲突'],
  ['skipped', '未匹配'],
  ['unchanged', '已存在'],
] as const
type Mode = (typeof tabs)[number][0]
type Group = (typeof groups)[number][0]
type Preview = {
  token: string | null
  created: number
  total: number
  ready: number
  stars: number
  notes: number
  tags: number
  conflicts: number
  changed: number
  missing: number
  unchanged: number
  projects: number
  examples: { path: string; detail: string; status: Group }[]
}
type Plan = { summary: Preview; blob: Blob; mid: number }
type Props = {
  mounts: MountItem[]
  initialId?: number
  currentId?: number
  onClose: () => void
  onDone: (id: number, r: BatchReceipt) => void
}

async function post(mid: number, path: string, body: BodyInit, token?: string) {
  const response = await fetch('/api/mounts/' + mid + '/annotations/' + path, {
    method: 'POST',
    headers: token
      ? { 'X-Findex-Preview': token }
      : typeof body === 'string'
        ? { 'Content-Type': 'application/json' }
        : {},
    body,
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(typeof data?.detail === 'string' ? data.detail : '无法处理此记录包，请检查目录和文件')
  }
  return response
}

function Picker({
  label,
  items,
  id,
  onChange,
}: {
  label: string
  items: MountItem[]
  id?: number
  onChange: (id: number) => void
}) {
  const selected = items.find((m) => m.id === id)
  return (
    <label className="at-picker">
      <span>{label}</span>
      <select
        className="fx-field"
        aria-label={label}
        value={selected?.id ?? ''}
        onChange={(e) => onChange(Number(e.target.value))}
      >
        <option disabled value="">
          请选择已启用的目录
        </option>
        {items.map((m) => (
          <option key={m.id} value={m.id}>
            {m.name} · {m.path}
          </option>
        ))}
      </select>
      {selected && (
        <small title={selected.path}>
          <Folder size={13} />
          <span>{selected.path}</span>
        </small>
      )}
    </label>
  )
}

function Summary({ data }: { data: Preview }) {
  const [group, filter] = useState<Group>('all')
  const missing = data.changed + data.missing
  const examples = data.examples.filter((i) => group === 'all' || i.status === group)
  return (
    <div className="at-review">
      <div className="at-line">
        <b>核对结果 · 共 {data.total.toLocaleString()} 条</b>
        <small>{formatDateTime(data.created)}</small>
      </div>
      <div className="at-metrics">
        {[
          [data.ready, '将补充'],
          [data.unchanged, '无需更改'],
          [missing, '未匹配'],
        ].map(([n, title]) => (
          <div key={title}>
            <strong>{n}</strong>
            <span>{title}</span>
          </div>
        ))}
      </div>
      <div className="at-bar" aria-hidden="true">
        {[data.ready, data.unchanged, missing].map((n, i) => (
          <span key={i} style={{ flex: Number(n) }} />
        ))}
      </div>
      <p>
        新增 {data.stars} 个星标、{data.notes} 条备注、{data.tags} 个标签关联。
        {data.projects > 0 && '含 ' + data.projects + ' 个按工程特征匹配的折叠项目。'}
      </p>
      {!!data.conflicts && (
        <p className="at-warning">
          {data.conflicts} 条备注不同，保留目标目录已有的备注。其他缺少的字段仍会补充。
        </p>
      )}
      {!!missing && (
        <p>
          找不到相对路径 {data.missing} 项，文件特征不一致 {data.changed} 项，均已跳过。
        </p>
      )}
      <div className="at-groups">
        {groups.map(([key, label]) => (
          <button
            key={key}
            type="button"
            className="fx-btn"
            aria-pressed={key === group}
            onClick={() => filter(key)}
          >
            {label}
          </button>
        ))}
      </div>
      <div className="at-list" aria-label="变更样例">
        {examples.map((item) => (
          <div key={item.path} data-status={item.status}>
            <b>{item.path}</b>
            <small>{item.detail}</small>
          </div>
        ))}
        {!examples.length && <p>此分类中没有记录</p>}
      </div>
      <small>每类最多展示 60 条。预览在 5 分钟内有效。</small>
    </div>
  )
}

export function TransferModal({ mounts, initialId, currentId, onClose, onDone }: Props) {
  const active = mounts.filter((m) => m.enabled)
  const first = active.find((m) => m.id === (initialId ?? currentId))?.id ?? active[0]?.id
  const [source, setSource] = useState<number | undefined>(first)
  const [target, setTarget] = useState<number | undefined>(first)
  const [mode, setMode] = useState<Mode>('backup')
  const [fields, setFields] = useState({ stars: true, notes: true, tags: true })
  const [file, setFile] = useState<File>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [plan, setPlan] = useState<Plan>()
  const input = useRef<HTMLInputElement>(null)
  const picker = active.filter((m) => mode !== 'direct' || m.id !== source)
  const from = active.find((m) => m.id === source)
  const to = picker.find((m) => m.id === target)
  const isBackup = mode === 'backup'
  const allowed =
    (mode === 'restore' ? !!file : !!from) && Object.values(fields).some(Boolean) && (isBackup || !!to)
  const fieldQuery = '?stars=' + fields.stars + '&notes=' + fields.notes + '&tags=' + fields.tags
  function clear() {
    setPlan(undefined)
    setNotice('')
    setError('')
  }
  function switchTo(next: Mode) {
    clear()
    setMode(next)
    setFile(undefined)
    setTarget(next === 'direct' ? active.find((m) => m.id !== source)?.id : first)
  }
  function accept(file?: File) {
    clear()
    setFile(undefined)
    if (!file) return
    if (file.size > 16 * 1024 ** 2) {
      setError('记录包过大，最多支持 16 MiB')
      return
    }
    if (!file.name.toLowerCase().endsWith('.findexpack')) {
      setError('请使用拾序导出的 .findexpack 文件')
      return
    }
    setFile(file)
  }
  async function submit() {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      if (plan?.summary.token) {
        if (plan.mid !== target) throw new Error('目标已变化，请重新预览')
        const response = await post(plan.mid, 'apply' + fieldQuery, plan.blob, plan.summary.token)
        onDone(plan.mid, await response.json())
        return
      }
      let blob: Blob
      if (mode === 'restore') blob = file!
      else {
        const exported = await post(source!, 'export', JSON.stringify(fields))
        blob = await exported.blob()
        if (isBackup) {
          const link = document.createElement('a')
          const url = URL.createObjectURL(blob)
          link.href = url
          link.download =
            '拾序-整理记录-' + new Date().toLocaleDateString('sv-SE') + '-' + source + '.findexpack'
          link.click()
          window.setTimeout(() => URL.revokeObjectURL(url), 30000)
          setNotice(
            '已生成 ' +
              exported.headers.get('X-Findex-Count') +
              ' 条整理记录，' +
              formatBytes(blob.size) +
              '。请查看下载。',
          )
          return
        }
      }
      const result = await post(target!, 'preview' + fieldQuery, blob)
      setPlan({ summary: await result.json(), blob, mid: target! })
    } catch (e) {
      setError(e instanceof Error ? e.message : '操作失败，请重试')
      setPlan(undefined)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog kind="transfer" label="备份与迁移" onClose={onClose} locked={busy}>
      <header className="fx-header">
        <h2>
          <ArchiveRestore size={18} />
          备份与迁移
        </h2>
        <button className="fx-btn" onClick={onClose} disabled={busy} aria-label="关闭备份与迁移">
          <X size={17} />
        </button>
      </header>
      <nav className="at-tabs">
        {tabs.map(([id, text, Icon]) => (
          <button aria-pressed={mode === id} key={id} disabled={busy} onClick={() => switchTo(id)}>
            <Icon size={15} />
            {text}
          </button>
        ))}
      </nav>
      <div className="fx-scroll at-main" key={mode + (plan ? 'check' : 'setup')}>
        <fieldset disabled={busy}>
          {plan && to ? (
            <>
              <div className="at-destination">
                <Folder size={18} />
                <div>
                  <b>恢复到「{to.name}」</b>
                  <small>{to.path}</small>
                </div>
              </div>
              <Summary data={plan.summary} />
            </>
          ) : (
            <>
              <h3>
                {isBackup
                  ? '带走你整理过的记录'
                  : mode === 'direct'
                    ? '把整理结果复制到另一个目录'
                    : '将记录包合并到本机索引'}
              </h3>
              <p>
                {isBackup
                  ? '按目录导出已有星标、备注和标签。可在换电脑或移除挂载前保存副本。'
                  : '请先同步目标目录。按索引中的相对路径和文件特征匹配，不会覆盖已有备注或移除其他标签。'}
              </p>
              {mode === 'restore' ? (
                <>
                  <input
                    ref={input}
                    type="file"
                    accept=".findexpack"
                    className="hidden"
                    aria-label="选择整理记录包"
                    onChange={(e) => {
                      accept(e.target.files?.[0])
                      e.target.value = ''
                    }}
                  />
                  <button
                    className="at-file"
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault()
                      accept(e.dataTransfer.files[0])
                    }}
                    onClick={() => input.current?.click()}
                  >
                    <FileUp size={24} />
                    <b>{file?.name ?? '选择或拖入整理记录包'}</b>
                    <small>
                      {file ? formatBytes(file.size) + ' · 点击更换' : '.findexpack · 最大 16 MiB'}
                    </small>
                  </button>
                </>
              ) : (
                <Picker
                  label="来源目录"
                  items={active}
                  id={source}
                  onChange={(n) => {
                    clear()
                    setSource(n)
                    if (n === target) setTarget(active.find((m) => m.id !== n)?.id)
                  }}
                />
              )}
              {!isBackup && (
                <Picker
                  label="目标目录"
                  items={picker}
                  id={target}
                  onChange={(n) => {
                    clear()
                    setTarget(n)
                  }}
                />
              )}
              {mode === 'direct' && active.length < 2 && (
                <p className="at-warning">请先挂载另一个目录，或导出备份供稍后恢复。</p>
              )}
              <div className="at-fields">
                {options.map(([k, title, Icon]) => (
                  <label key={k} data-on={fields[k]}>
                    <Icon size={16} />
                    {title}
                    <input
                      type="checkbox"
                      checked={fields[k]}
                      onChange={(e) => {
                        clear()
                        setFields({ ...fields, [k]: e.target.checked })
                      }}
                    />
                  </label>
                ))}
              </div>
              <small>
                {mode === 'restore'
                  ? '只恢复勾选的内容。同名标签使用本机已有颜色。'
                  : '包含失联条目的已有记录。排除扫描规则自动生成的标签、AI 摘要、索引正文和 API 密钥。'}
              </small>
              <div className="at-tip">
                <ShieldCheck size={18} />
                <div>
                  <b>{isBackup ? '仅导出整理记录，不含原文件' : '只补充缺失信息，不移动文件'}</b>
                  <p>
                    {isBackup
                      ? '记录包是明文，含相对路径、文件特征和选中的信息。请妥善保管。每次最多 10,000 条、16 MiB。'
                      : '匹配采用索引中保存的文件大小、快速指纹等信息，不重新读取文件。恢复后 60 秒内可按 Ctrl + Z 撤销本批变更。'}
                  </p>
                </div>
              </div>
            </>
          )}
        </fieldset>
        {error && (
          <div className="fx-error" role="alert">
            {error}
          </div>
        )}
        {notice && (
          <div role="status" className="at-destination">
            <CheckCircle2 size={17} />
            {notice}
          </div>
        )}
      </div>
      <footer className="fx-footer">
        <button className="fx-btn" disabled={busy} onClick={plan ? clear : onClose}>
          {plan ? '返回调整' : '关闭'}
        </button>
        <button
          className="fx-btn fx-main"
          disabled={busy || !allowed || (!!plan && !plan.summary.token)}
          onClick={submit}
        >
          {busy ? (
            <Loader2 size={15} className="animate-spin" />
          ) : isBackup ? (
            <Download size={15} />
          ) : plan ? (
            <Check size={15} />
          ) : (
            <ArrowRight size={15} />
          )}
          {busy
            ? '正在处理…'
            : isBackup
              ? '下载记录包'
              : plan
                ? plan.summary.ready
                  ? '确认恢复 ' + plan.summary.ready + ' 项'
                  : '没有需要恢复的记录'
                : '预览恢复'}
        </button>
      </footer>
    </Dialog>
  )
}
