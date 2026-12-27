import { useState } from 'react'
import { Download, FileSpreadsheet, Loader2, X } from 'lucide-react'
import { Dialog } from './Dialog'
import { entryScope } from '../api'
import type { SearchState } from './searchState'

type Props = {
  state: SearchState
  total: number
  selected: number[]
  label: string
  onClose: () => void
  onDone: () => void
}
const extras = [
  ['absolute', '完整路径', '包含盘符、上级目录，可能含有电脑用户名'],
  ['notes', '手工备注', '包含手动追加或修改的备注'],
  ['summaries', '智能摘要', '仅包含已生成的摘要，不会调用模型'],
] as const

export function InventoryModal({ state, total, selected, label, onClose, onDone }: Props) {
  const [onlySelection, setOnlySelection] = useState(!!selected.length && selected.length <= 5000)
  const [extra, setExtra] = useState({ absolute: false, notes: false, summaries: false })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const count = onlySelection ? selected.length : total
  async function download() {
    setBusy(true)
    setError('')
    try {
      const scope = {
        ...entryScope(state.nav, state.search, state.filters),
        sort_by: state.sortBy,
        sort_dir: state.sortDir,
      }
      const res = await fetch('/api/entries/inventory', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scope,
          ...extra,
          expected: count,
          selected: onlySelection ? selected : undefined,
        }),
      })
      if (!res.ok) {
        const detail = await res.json().catch(() => null)
        throw new Error(typeof detail?.detail === 'string' ? detail.detail : '生成失败，请检查条件或缩小范围')
      }
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = '拾序-档案清单-' + new Date().toLocaleDateString('sv-SE') + '-' + count + '项.csv'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 30000)
      onDone()
    } catch (e) {
      setError(e instanceof Error ? e.message : '生成清单失败')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog kind="form" label="导出档案清单" onClose={onClose} locked={busy}>
      <header className="fx-header">
        <h2 className="flex items-center gap-2 font-semibold text-base">
          <FileSpreadsheet size={18} />
          导出档案清单
        </h2>
        <button className="fx-btn" aria-label="关闭导出清单" disabled={busy} onClick={onClose}>
          <X size={17} />
        </button>
      </header>
      <fieldset className="fx-scroll min-w-0 space-y-4 px-5 py-4" disabled={busy}>
        <div className="flex flex-wrap gap-2">
          <button
            className="fx-btn fx-outline"
            aria-pressed={!onlySelection}
            onClick={() => setOnlySelection(false)}
          >
            全部匹配 · {total.toLocaleString()}
          </button>
          {!!selected.length && (
            <button
              className="fx-btn fx-outline"
              disabled={selected.length > 5000}
              aria-pressed={onlySelection}
              onClick={() => setOnlySelection(true)}
            >
              仅选中 · {selected.length.toLocaleString()}
            </button>
          )}
        </div>
        <div className="p-3 rounded-xl break-all bg-[var(--bg-canvas)]">
          <b>
            {label} · {count.toLocaleString()} 项
          </b>
          <p className="fx-sub mt-1">
            按当前排序导出文件名、目录、相对路径、类型、扩展名、字节数、修改时间、星标和标签。不会复制文件或导出正文。
          </p>
        </div>
        <h3 className="font-semibold">可选字段</h3>
        {extras.map(([k, name, hint]) => (
          <label key={k} className="flex items-start gap-2 cursor-pointer">
            <input
              className="mt-1 accent-[var(--accent)]"
              type="checkbox"
              checked={extra[k]}
              onChange={(e) => setExtra({ ...extra, [k]: e.target.checked })}
            />
            <span>
              {name}
              <small className="fx-sub block">{hint}</small>
            </span>
          </label>
        ))}
        {count > 100000 && <div className="fx-error">每次最多导出 10 万项，请先筛选。</div>}
        {error && (
          <div role="alert" className="fx-error">
            {error}
          </div>
        )}
      </fieldset>
      <footer className="fx-footer">
        <span className="fx-sub">CSV · UTF-8 · 最大 64 MiB</span>
        <button className="fx-btn fx-main" disabled={!count || count > 100000 || busy} onClick={download}>
          {busy ? <Loader2 size={15} className="animate-spin" /> : <Download size={15} />}
          {busy ? '生成中…' : '下载清单'}
        </button>
      </footer>
    </Dialog>
  )
}
