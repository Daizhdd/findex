import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Copy, FileSearch, Pencil, Sparkles, X } from 'lucide-react'
import { api } from '../api'
import type { SmartCollection, SmartCollectionRules, TagItem } from '../types'
import { CATEGORY_STYLE, formatBytes } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import { CollectionRulesEditor } from './CollectionRulesEditor'
import { Dialog } from './Dialog'

interface CollectionModalProps {
  source?: SmartCollection
  duplicate?: boolean
  collections: SmartCollection[]
  tags: TagItem[]
  onClose: () => void
  onSaved: (saved: SmartCollection) => void
}

function copyName(source: string, collections: SmartCollection[]) {
  const names = new Set(collections.map(c => c.name))
  const clean = source.trim()
  for (let i = 1; ; i++) {
    const suffix = i === 1 ? ' 副本' : ' 副本 ' + i
    const base = Array.from(clean).slice(0, 60 - suffix.length).join('').trimEnd()
    const name = (base || '智能合集') + suffix
    if (!names.has(name)) return name
  }
}

type Matches = Awaited<ReturnType<typeof api.previewCollection>>

function useMatches(rules: SmartCollectionRules, invalid: boolean) {
  const [result, setResult] = useState<{ rules: SmartCollectionRules; data?: Matches; error?: string }>()
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    if (invalid) return
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(async () => {
      try {
        const data = await api.previewCollection(rules, signal)
        if (!signal.aborted) setResult({ rules, data })
      } catch (err) {
        if (!signal.aborted) setResult({ rules, error: err instanceof Error ? err.message : '预览失败' })
      }
    }, 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [rules, invalid, retry])
  return {
    ...(!invalid && result?.rules === rules ? result : {}),
    reload: () => { setResult(undefined); setRetry(n => n + 1) },
  }
}

export function CollectionModal({ source, duplicate, collections, tags, onClose, onSaved }: CollectionModalProps) {
  const editing = source && !duplicate
  const title = editing ? '编辑智能合集' : duplicate ? '复制为新合集' : '新建智能合集'
  const Icon = editing ? Pencil : duplicate ? Copy : Sparkles
  const id = useId()
  const nameField = useRef<HTMLInputElement>(null)
  const [name, setName] = useState(() => duplicate && source ? copyName(source.name, collections) : source?.name ?? '')
  const [description, setDescription] = useState(source?.description ?? '')
  const [initial] = useState<SmartCollectionRules>(() => source?.rules ?? {})
  const [rules, setRules] = useState(initial)
  const [ruleError, setRuleError] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [previewOpen, setPreviewOpen] = useState(false)
  const { data, error: previewError, reload } = useMatches(rules, Boolean(ruleError))
  const count = data ? data.total.toLocaleString() + ' 项' : previewError ? '预览失败' : ruleError ? '待修正' : '检索中…'

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (saving || ruleError) return
    if (!name.trim()) {
      setError('请给智能合集起个名字')
      setPreviewOpen(false)
      requestAnimationFrame(() => nameField.current?.focus())
      return
    }
    setSaving(true)
    setError('')
    const body = { name: name.trim(), description: description.trim(), icon: source?.icon ?? 'sparkles', rules }
    try {
      const saved = editing ? await api.updateCollection(source.id, body) : await api.createCollection(body)
      onSaved(saved)
    } catch (err) {
      setError(err instanceof Error ? err.message : '保存失败，请重试')
      setPreviewOpen(false)
      setSaving(false)
    }
  }

  return (
    <Dialog kind="collection" label={title} onClose={onClose} locked={saving}>
      <header className="fx-header">
        <div className="flex min-w-0 items-center gap-2.5">
          <Icon size={18} className="shrink-0 text-[var(--accent)]" />
          <h2>{title}</h2>
        </div>
        <button type="button" onClick={onClose} disabled={saving} aria-label="关闭智能合集" className="fx-btn fx-icon">
          <X size={18} />
        </button>
      </header>
      <form onSubmit={submit} className="flex min-h-0 flex-1 flex-col">
        <div className="px-3 pt-3 md:hidden">
          <div className="fx-options" role="group" aria-label="合集设置">
            <button type="button" className="fx-btn flex-1" aria-pressed={!previewOpen} onClick={() => setPreviewOpen(false)}>编辑规则</button>
            <button type="button" className="fx-btn flex-1" aria-pressed={previewOpen} onClick={() => setPreviewOpen(true)}>预览 · {count}</button>
          </div>
        </div>
        <div className="grid min-h-0 flex-1 grid-cols-1 grid-rows-1 md:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          <div className={'fx-scroll ' + (previewOpen ? 'max-md:hidden' : '')}>
            <fieldset disabled={saving} className="min-w-0 space-y-4 px-5 py-4 max-sm:px-3">
              {duplicate && <p className="fx-sub">修改副本不会影响原合集「{source?.name}」。</p>}
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <label htmlFor={id + '-name'} className="fx-label">合集名称</label>
                  <input data-initial ref={nameField} id={id + '-name'} maxLength={60} value={name}
                    onChange={e => { setName(e.target.value); setError('') }}
                    placeholder="例如：待核对的发票" className="fx-field w-full" />
                </div>
                <div className="space-y-1">
                  <label htmlFor={id + '-description'} className="fx-label">简短说明（可选）</label>
                  <input id={id + '-description'} maxLength={200} value={description}
                    onChange={e => setDescription(e.target.value)}
                    placeholder="说明收录范围" className="fx-field w-full" />
                </div>
              </div>
              <CollectionRulesEditor initial={initial} tags={tags} onChange={(next, message) => {
                setRules(next)
                setRuleError(message)
                setError('')
              }} />
            </fieldset>
          </div>
          <section aria-label="匹配预览" className={'fx-scroll bg-[var(--bg-canvas)] p-4 md:border-l md:border-[var(--border-subtle)] ' + (!previewOpen ? 'max-md:hidden' : '')}>
            <div className="flex items-center justify-between gap-2">
              <h3 className="fx-label">匹配预览</h3>
              <span role="status" className="font-semibold tabular-nums text-[var(--accent)]">{count}</span>
            </div>
            <p className="fx-sub mt-1 mb-3">按全部档案预览，不叠加当前搜索和临时筛选。</p>
            {previewError && (
              <p className="fx-error">{previewError} <button type="button" className="underline" onClick={reload}>重试</button></p>
            )}
            {ruleError && (
              <div className="my-12 space-y-2 text-center">
                <FileSearch size={25} className="mx-auto text-[var(--ink-muted)]" />
                <p className="font-medium">规则存在待修正项</p>
                <p className="fx-sub">修正错误条件后，将自动更新匹配预览。</p>
              </div>
            )}
            {!ruleError && !previewError && !data && (
              <p className="fx-sub my-12 text-center">正在检索匹配的档案…</p>
            )}
            {data && (data.total ? (
              <>
                <ul className="divide-y divide-[var(--border-subtle)]">
                  {data.sample.map(item => {
                    const rel = item.rel_path.replaceAll('\\', '/')
                    const dir = rel.includes('/') ? ' / ' + rel.slice(0, rel.lastIndexOf('/')) : ''
                    return (
                      <li key={item.id} title={item.path} className="flex items-center gap-2.5 py-2.5">
                        <span className="shrink-0" style={{ color: CATEGORY_STYLE[item.category]?.colorVar }}>
                          <CategoryIcon category={item.category} className="size-4" />
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-medium">{item.name}</p>
                          <p className="fx-sub truncate">{item.mount_name}{dir}</p>
                        </div>
                        <span className="fx-sub shrink-0">{formatBytes(item.size)}</span>
                      </li>
                    )
                  })}
                </ul>
                {data.total > data.sample.length && <p className="fx-sub mt-2">仅列出最近修改的 {data.sample.length} 项</p>}
              </>
            ) : (
              <div className="my-12 space-y-2 text-center">
                <FileSearch size={25} className="mx-auto text-[var(--ink-muted)]" />
                <p className="font-medium">还没有匹配的档案</p>
                <p className="fx-sub">可以先保存，之后符合条件的档案会自动加入。</p>
              </div>
            ))}
          </section>
        </div>
        {(ruleError || error) && <p role="alert" className="fx-error mx-3 mb-2 max-h-[16dvh] overflow-auto">{ruleError || error}</p>}
        <footer className="fx-footer">
          <p className="fx-sub hidden sm:block">只保存规则，原文件位置不变。</p>
          <div className="ml-auto flex items-center gap-2">
            <button type="button" className="fx-btn" disabled={saving} onClick={onClose}>取消</button>
            <button type="submit" className="fx-btn fx-main" disabled={saving || !!ruleError}>
              {saving ? '保存中…' : editing ? '保存修改' : '创建智能合集'}
            </button>
          </div>
        </footer>
      </form>
    </Dialog>
  )
}
