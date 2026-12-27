import { useEffect, useState } from 'react'
import { ArrowRight, Check, Loader2, Merge, Pencil, Plus, Search, Tag, Trash2, Undo2, X } from 'lucide-react'
import { api, request } from '../api'
import type { TagItem } from '../types'
import { Dialog } from './Dialog'
import './tagLibrary.css'

const colors = ['#C5522D', '#2D7554', '#2B6294', '#B27816', '#784B88', '#5A564D']
const actions = [
  ['edit', '编辑', Pencil],
  ['merge', '合并', Merge],
  ['delete', '删除', Trash2],
] as const
type Action = (typeof actions)[number][0]
type Plan = {
  revision: string
  old: string
  name: string
  affected: number
  overlap: number
  collections: string[]
  searches: string[]
  auto_rules: string[]
}
export type TagUndo = {
  token: string
  expires: number
  id: number
  previous: string
  destination: number | null
}
type Props = {
  tags: TagItem[]
  focus?: number
  undo: TagUndo | null
  onUpdate: (undo: TagUndo | null, source?: number, target?: number | null) => void
  onClose: () => void
}
export function TagLibrary({ tags, focus, undo, onUpdate, onClose }: Props) {
  const first = tags.find((t) => t.id === focus) ?? tags[0]
  const [id, setId] = useState<number | undefined>(first?.id)
  const [name, setName] = useState(first?.name ?? '')
  const [color, setColor] = useState(first?.color ?? colors[0])
  const [query, setQuery] = useState('')
  const [action, setAction] = useState<Action>('edit')
  const [target, setTarget] = useState<number>()
  const [plan, setPlan] = useState<Plan>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    if (!undo) return
    const timer = window.setInterval(() => {
      const time = Date.now()
      setNow(time)
      if (time >= undo.expires) window.clearInterval(timer)
    }, 1000)
    return () => clearInterval(timer)
  }, [undo])
  const current = tags.find((t) => t.id === id)
  const filtered = tags.filter((t) => t.name.toLowerCase().includes(query.trim().toLowerCase()))
  const valid =
    action === 'merge'
      ? !!target
      : action === 'delete'
        ? !!current && !current.count && !current.auto_rule_count
        : !!name.trim() && (!id || name.trim() !== current?.name || color !== current?.color)
  const reset = () => {
    setError('')
    setPlan(undefined)
    setNotice('')
  }
  function choose(tag?: TagItem) {
    reset()
    setId(tag?.id)
    setName(tag?.name ?? '')
    setColor(tag?.color ?? colors[0])
    setAction('edit')
    setTarget(undefined)
  }
  async function submit() {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      if (!id) {
        if (tags.some((t) => t.name === name.trim())) throw new Error('已有同名标签，请在左侧选择它')
        const created = await api.createTag(name.trim(), color)
        setQuery('')
        choose(created)
        onUpdate(undo)
        setNotice('已创建「' + created.name + '」')
      } else {
        const body =
          action === 'edit'
            ? { action, name: name.trim(), color }
            : action === 'merge'
              ? { action, target }
              : { action }
        const init = { method: 'POST', body: JSON.stringify({ ...body, revision: plan?.revision }) }
        if (!plan) {
          setPlan(await request<Plan>('/api/tags/' + id + '/preview', init))
          return
        }
        const result = await request<{ token: string; destination: number | null }>(
          '/api/tags/' + id + '/apply',
          init,
        )
        const next =
          action === 'edit'
            ? { ...current!, name: name.trim(), color }
            : tags.find((t) => t.id === result.destination)
        setQuery('')
        choose(next)
        setNow(Date.now())
        onUpdate({ ...result, expires: Date.now() + 60000, id, previous: plan.old }, id, result.destination)
      }
    } catch (err) {
      setPlan(undefined)
      setError(err instanceof Error ? err.message : '保存失败')
    } finally {
      setBusy(false)
    }
  }
  async function restore() {
    if (!undo) return
    setBusy(true)
    setError('')
    try {
      await request('/api/tags/undo', { method: 'POST', body: JSON.stringify({ token: undo.token }) })
      choose()
      setQuery('')
      setNotice('已恢复「' + undo.previous + '」和相关规则')
      onUpdate(null)
    } catch (err) {
      setError(err instanceof Error ? err.message : '撤销失败')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog kind="tags" label="标签管理" onClose={onClose} locked={busy}>
      <header className="fx-header">
        <h2 className="text-base font-semibold flex items-center gap-2">
          <Tag size={17} />
          标签管理 <small className="fx-sub">{tags.length} 个</small>
        </h2>
        <button className="fx-btn" disabled={busy} aria-label="关闭标签管理" onClick={onClose}>
          <X size={18} />
        </button>
      </header>
      <div className="tl-columns">
        <aside>
          <div className="tl-search">
            <Search size={15} />
            <input
              aria-label="查找标签"
              placeholder="查找标签"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          <div className="tl-list">
            <button
              className="nav-row"
              disabled={busy}
              onClick={() => choose()}
              aria-current={!id ? 'page' : undefined}
            >
              <Plus size={15} />
              新建标签
            </button>
            {filtered.map((t) => (
              <button
                key={t.id}
                className="nav-row"
                aria-current={t.id === id ? 'page' : undefined}
                disabled={busy}
                onClick={() => choose(t)}
              >
                <Tag size={15} style={{ color: t.color }} />
                <span className="flex-1 truncate">{t.name}</span>
                <small>{t.count ?? 0}</small>
              </button>
            ))}
            {!filtered.length && query && <p>未找到标签</p>}
          </div>
        </aside>
        <fieldset disabled={busy} className="tl-edit">
          {id && !current ? (
            <p>标签列表正在更新，若已移除请重新选择。</p>
          ) : (
            <>
              <h3>{current?.name ?? '创建一个标签'}</h3>
              {current && (
                <div className="tl-tabs">
                  {actions.map(([key, text, Icon]) => (
                    <button
                      key={key}
                      className="fx-btn"
                      aria-pressed={key === action}
                      onClick={() => {
                        reset()
                        setAction(key)
                      }}
                    >
                      <Icon size={14} />
                      {text}
                    </button>
                  ))}
                </div>
              )}
              {action === 'edit' && (
                <>
                  <label>
                    标签名称
                    <input
                      className="fx-field w-full mt-2"
                      maxLength={40}
                      placeholder="例如，待签合同"
                      aria-label="标签名称"
                      value={name}
                      onChange={(e) => {
                        reset()
                        setName(e.target.value)
                      }}
                    />
                  </label>
                  <span>显示颜色</span>
                  <div className="tl-colors">
                    {colors.map((c) => (
                      <button
                        key={c}
                        aria-pressed={color === c}
                        aria-label={'标签颜色 ' + c}
                        style={{ background: c }}
                        onClick={() => {
                          reset()
                          setColor(c)
                        }}
                      >
                        {color === c && <Check size={14} />}
                      </button>
                    ))}
                    <input
                      type="color"
                      value={color}
                      aria-label="自定义颜色"
                      onChange={(e) => {
                        reset()
                        setColor(e.target.value)
                      }}
                    />
                    <small className="fx-sub">{color.toUpperCase()}</small>
                  </div>
                  {name.trim() && (
                    <div className="tl-sample">
                      <Tag size={15} style={{ color }} />
                      {name.trim()}
                    </div>
                  )}
                </>
              )}
              {action === 'merge' && (
                <>
                  <label>
                    合并到
                    <select
                      className="fx-field mt-2 w-full"
                      aria-label="目标标签"
                      value={target ?? ''}
                      onChange={(e) => {
                        reset()
                        setTarget(Number(e.target.value))
                      }}
                    >
                      <option value="">选择保留的标签</option>
                      {tags
                        .filter((t) => t.id !== id)
                        .map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}（{t.count ?? 0}）
                          </option>
                        ))}
                    </select>
                  </label>
                  <p>重复关联只保留一份，优先保留手工标记。原标签名会移除。</p>
                </>
              )}
              {!!current?.auto_rule_count && (
                <p>被 {current.auto_rule_count} 条自定义自动规则引用。合并时会同步更换目标标签，直接删除前需先解除引用。</p>
              )}
              {action === 'delete' && (
                <p>
                  {current?.count
                    ? '该标签仍在使用。可以先合并到其他标签，或移除文件关联。'
                    : '仅可删除没有关联、规则和常用搜索引用的空标签。'}
                </p>
              )}
              {plan && (
                <section className="tl-preview" role="status">
                  <b>
                    {plan.old}{' '}
                    {action === 'delete' ? (
                      '将被移除'
                    ) : plan.old === plan.name ? (
                      '将更新颜色'
                    ) : (
                      <>
                        <ArrowRight size={14} /> {plan.name}
                      </>
                    )}
                  </b>
                  <p>
                    涉及 {plan.affected} 条关联
                    {action === 'merge' ? '，其中 ' + plan.overlap + ' 条重复' : ''}
                  </p>
                  <p>自定义自动规则 · {plan.auto_rules.length} 条 {plan.auto_rules.join('、')}</p>
                  <p>相关智能合集 · {plan.collections.join('、') || '无'}</p>
                  <p>相关常用搜索范围 · {plan.searches.join('、') || '无'}</p>
                  {action !== 'delete' && <p>会同步更新关联规则。搜索框中手写的关键词保持原样。</p>}
                </section>
              )}
            </>
          )}
        </fieldset>
      </div>
      {undo && undo.expires > now && (
        <div className="tl-undo" role="status">
          <span>已更新「{undo.previous}」</span>
          <button className="fx-btn" aria-label="撤销标签变更" disabled={busy} onClick={restore}>
            <Undo2 size={15} />
            撤销 · {Math.ceil((undo.expires - now) / 1000)} 秒
          </button>
        </div>
      )}
      {(error || notice) && (
        <div className={error ? 'fx-error' : 'tl-undo'} role={error ? 'alert' : 'status'}>
          {error || notice}
        </div>
      )}
      <footer className="fx-footer">
        <span className="fx-sub">只修改本机索引</span>
        <button className="fx-btn fx-main" disabled={busy || !valid || (!!id && !current)} onClick={submit}>
          {busy && <Loader2 size={14} className="animate-spin" />}
          {!id
            ? '创建标签'
            : !plan
              ? '预览影响'
              : action === 'merge'
                ? '确认合并'
                : action === 'delete'
                  ? '确认删除'
                  : '确认修改'}
        </button>
      </footer>
    </Dialog>
  )
}
