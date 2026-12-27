import { useEffect, useState } from 'react'
import { ArrowLeft, Check, ListFilter, Loader2, Pencil, Play, Plus, Tag, Trash2, X } from 'lucide-react'
import { api, request, type BatchReceipt } from '../api'
import type { OverviewData } from '../types'
import { formatBytes, formatRelativeTime } from '../utils'
import { Dialog } from './Dialog'
import './autoTagRules.css'

const endpoint = '/api/auto-tag-rules'
const empty = {
  mount_id: null as number | null, folder: '', folder_recursive: true,
  categories: [] as string[], exts: [] as string[], name_contains: '', path_contains: '',
  min_size: null as number | null, max_size: null as number | null, is_project: null as boolean | null,
}
type Conditions = typeof empty
type Rule = {
  id: number; name: string; enabled: boolean; tag_id: number; tag_color: string; tag_name: string
  rules: Conditions; summary: string; last_run_at: number | null; last_matched: number; last_added: number
  last_mount_id: number | null
}
type Draft = Pick<Rule, 'name' | 'enabled' | 'tag_id' | 'rules'> & { id?: number }
type Preview = {
  total_matched: number; new_assignments: number; already_tagged: number; revision: string
  samples: { id: number; name: string; rel_path: string; mount_name: string; size: number; already_tagged: boolean; tag_name: string }[]
}
type Props = {
  data: OverviewData
  onClose: () => void
  onUpdate: () => void
  onDone: (result: BatchReceipt) => void
}
const send = <T,>(path: string, body?: unknown, method = 'POST') =>
  request<T>(endpoint + path, { method, body: JSON.stringify(body) })

function message(err: unknown) {
  const text = err instanceof Error ? err.message : '操作失败，请重试'
  if (text.startsWith('[')) {
    try { return JSON.parse(text)[0].msg.replace('Value error, ', '') } catch { return '请检查规则条件' }
  }
  return text
}

function Matches({ plan, hint }: { plan?: Preview; hint: string }) {
  return <section className="ar-matches" aria-label="命中预览">
    <h3>命中预览</h3>
    <div role="status" className="ar-stats">
      {plan ? <>
        <span>总命中 <b>{plan.total_matched}</b></span>
        <span>待补标 <b>{plan.new_assignments}</b></span>
        <span>已跳过 <b>{plan.already_tagged}</b></span>
      </> : <p>{hint || '正在查询本机索引…'}</p>}
    </div>
    {plan && (plan.total_matched ? <>
      <p className="fx-sub">展示 {plan.samples.length} 条样例，已有标签自动跳过</p>
      {plan.samples.map(s => <div className="ar-sample" key={s.id + '-' + s.tag_name}>
        <div><strong>{s.name}</strong><small>{formatBytes(s.size)}</small></div>
        <p className="fx-sub">{s.mount_name} / {s.rel_path}</p>
        <small className={s.already_tagged ? 'fx-sub' : 'ar-add'}>{s.already_tagged ? '已有' : '将添加'}「{s.tag_name}」</small>
      </div>)}
    </> : <p>目前没有符合条件的档案。可调整条件，或保留规则等待下次扫描。</p>)}
  </section>
}

export default function AutoTagRulesModal({ data, onClose, onUpdate, onDone }: Props) {
  const [rules, setRules] = useState<Rule[]>()
  const [draft, setDraft] = useState<Draft>()
  const [extensions, setExtensions] = useState('')
  const [newTag, setNewTag] = useState('')
  const [run, setRun] = useState<Rule | 'all'>()
  const [remove, setRemove] = useState<Rule>()
  const [plan, setPlan] = useState<Preview>()
  const [hint, setHint] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [retry, setRetry] = useState(0)
  const r = draft?.rules
  const enabled = rules?.filter(item => item.enabled).length ?? 0
  const target = run === 'all' ? '全部启用规则' : run?.name
  const valid = r && (r.mount_id || r.categories.length || r.exts.length || r.name_contains.trim() ||
    r.path_contains.trim() || r.min_size || r.max_size !== null || r.is_project !== null)
  const warning = !draft ? '' : !draft.tag_id ? '请先选择或创建目标标签' : !valid ? '设置至少一项匹配条件后自动预览' : ''
  const input = draft && { name: draft.name.trim() || '试跑', tag_id: draft.tag_id, enabled: draft.enabled, rules: draft.rules }
  const payload = JSON.stringify(input)
  const canSave = !!(plan && draft?.name.trim() && !warning)
  const canApply = !!(plan?.new_assignments && (!draft || (canSave && draft.enabled)))

  useEffect(() => {
    const controller = new AbortController()
    request<Rule[]>(endpoint, { signal: controller.signal }).then(setRules).catch(err => {
      if (!controller.signal.aborted) setError(message(err))
    })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if ((!payload && !run) || warning) return
    const controller = new AbortController()
    const path = !run ? '/preview' : run === 'all' ? '/preview-all' : '/' + run.id + '/preview'
    const timer = window.setTimeout(async () => {
      try {
        const result = await request<Preview>(endpoint + path, { method: 'POST', body: payload, signal: controller.signal })
        if (!controller.signal.aborted) setPlan(result)
      } catch (err) {
        if (!controller.signal.aborted) setHint(message(err))
      }
    }, run || retry ? 0 : 320)
    return () => { clearTimeout(timer); controller.abort() }
  }, [draft, payload, run, warning, retry])

  function reset() {
    setError('')
    setHint('')
    setPlan(undefined)
    setRetry(0)
  }
  function back() {
    reset()
    setDraft(undefined)
    setRun(undefined)
    setRemove(undefined)
  }
  function edit(rule?: Rule) {
    reset()
    setNewTag('')
    setExtensions(rule?.rules.exts.join(', ') ?? '')
    setDraft(rule ?? { name: '', enabled: true, tag_id: data.tags[0]?.id ?? 0, rules: empty })
  }
  function update(changes: Partial<Draft>) {
    if (!draft) return
    reset()
    // Requery even if the normalized request stays identical (e.g. a trailing comma).
    setDraft({ ...draft, ...changes })
  }
  function change(fields: Partial<Conditions>) {
    update({ rules: { ...empty, ...r, ...fields } })
  }
  async function perform(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await action() } catch (err) { setError(message(err)) } finally { setBusy(false) }
  }
  function upsert(rule: Rule) {
    setRules(prev => [rule, ...(prev ?? []).filter(item => item.id !== rule.id)])
    onUpdate()
  }
  function save(apply: boolean) {
    if (!plan) return
    void perform(async () => {
      let saved = run && run !== 'all' ? run : undefined
      if (draft) {
        saved = await send<Rule>(draft.id ? '/' + draft.id : '', input, draft.id ? 'PATCH' : 'POST')
        upsert(saved)
        if (!apply) return back()
      }
      try {
        onDone(await send<BatchReceipt>(saved ? '/' + saved.id + '/apply' : '/apply-all', { revision: plan.revision }))
      } catch (err) {
        if (draft && saved) {
          setDraft(undefined)
          setRun(saved)
        }
        setPlan(undefined)
        setRetry(v => v + 1)
        throw draft && saved ? new Error('规则已保存，补标未确认。' + message(err)) : err
      }
    })
  }

  return <Dialog kind="auto-rules" label="自动规则" locked={busy} onClose={onClose}>
    <header className="fx-header">
      <h2 className="flex items-center gap-2">
        {draft || run ? <button className="fx-btn fx-icon" aria-label="返回规则列表" disabled={busy} onClick={back}><ArrowLeft size={17} /></button> : <ListFilter size={18} />}
        {draft ? draft.id ? '编辑规则' : '新建规则' : run ? '确认补标' : '自动规则'}
      </h2>
      <button className="fx-btn fx-icon" aria-label="关闭自动规则" disabled={busy} onClick={onClose}><X size={18} /></button>
    </header>
    <div className="fx-scroll" key={draft ? 'edit' : run ? 'run' : 'list'}>
      {draft && r ? <div className="ar-editor">
        <fieldset disabled={busy} className="ar-form">
          <label>规则名称<input className="fx-field" maxLength={60} placeholder="例如，季度报表" value={draft.name}
            onChange={e => update({ name: e.target.value })} /></label>
          <label>目标标签<select className="fx-field" value={draft.tag_id} onChange={e => update({ tag_id: Number(e.target.value) })}>
            <option value={0}>＋ 新建标签</option>
            {data.tags.map(t => <option value={t.id} key={t.id}>{t.name}</option>)}
          </select></label>
          {!draft.tag_id && <div className="ar-wide ar-inline">
            <input className="fx-field" aria-label="新标签名称" placeholder="新标签名称" maxLength={40} value={newTag} onChange={e => setNewTag(e.target.value)} />
            <button className="fx-btn fx-outline" disabled={!newTag.trim()} onClick={() => void perform(async () => {
              const tag = await api.createTag(newTag.trim(), '#2D7554')
              update({ tag_id: tag.id })
              onUpdate()
            })}><Plus size={14} />创建标签</button>
          </div>}
          <h3 className="ar-wide">匹配条件 <small className="fx-sub">不同条件同时满足</small></h3>
          <label>挂载目录<select className="fx-field" value={r.mount_id ?? ''} onChange={e => change({ mount_id: Number(e.target.value) || null, folder: '', folder_recursive: true })}>
            <option value="">所有启用目录</option>
            {r.mount_id && !data.mounts.some(m => m.id === r.mount_id) && <option value={r.mount_id}>目录已移除</option>}
            {data.mounts.map(m => <option value={m.id} key={m.id}>{m.name}{m.enabled ? '' : '（停用）'}</option>)}
          </select></label>
          <label>子目录<input className="fx-field" disabled={!r.mount_id} placeholder={r.mount_id ? '如 资料/报表' : '先选择挂载目录'} value={r.folder} onChange={e => change({ folder: e.target.value })} /></label>
          {r.mount_id && <label className="ar-wide ar-check"><input type="checkbox" checked={r.folder_recursive} onChange={e => change({ folder_recursive: e.target.checked })} />含下级子目录{!r.folder_recursive && <small className="fx-sub">仅当前层</small>}</label>}
          <div className="ar-wide">分类 <small className="fx-sub">可多选，留空不限</small>
            <div className="ar-cats">{Object.entries(data.category_meta).map(([key, meta]) => {
              const active = r.categories.includes(key)
              return <button key={key} className="fx-btn fx-outline" aria-pressed={active}
                onClick={() => change({ categories: active ? r.categories.filter(c => c !== key) : [...r.categories, key] })}>
                {active && <Check size={12} />}{meta.label}
              </button>
            })}</div>
          </div>
          <label>扩展名<input className="fx-field" placeholder="pdf, xlsx" value={extensions} onChange={e => {
            setExtensions(e.target.value)
            change({ exts: e.target.value.split(/[,，\s]+/).filter(Boolean) })
          }} /></label>
          <label>条目类型<select className="fx-field" value={String(r.is_project)} onChange={e => change({ is_project: e.target.value === 'null' ? null : e.target.value === 'true' })}>
            <option value="null">文件和工程</option><option value="false">仅文件</option><option value="true">仅工程</option>
          </select></label>
          <label>文件名包含<input className="fx-field" placeholder="如 报表" maxLength={255} value={r.name_contains} onChange={e => change({ name_contains: e.target.value })} /></label>
          <label>相对路径包含<input className="fx-field" placeholder="如 2026" maxLength={1024} value={r.path_contains} onChange={e => change({ path_contains: e.target.value })} /></label>
          {(['min_size', 'max_size'] as const).map(key => <label key={key}>{key === 'min_size' ? '最小' : '最大'}字节数
            <input type="number" className="fx-field" min={0} step={1} placeholder="不限" value={r[key] ?? ''}
              onChange={e => change({ [key]: e.target.value === '' ? null : Number(e.target.value) })} /></label>)}
          <label className="ar-wide ar-check"><input type="checkbox" checked={draft.enabled} onChange={e => update({ enabled: e.target.checked })} />启用后，扫描时自动补标</label>
        </fieldset>
        <Matches plan={plan} hint={warning || hint} />
      </div> : run ? <div className="ar-review">
        <h3>{target}{run !== 'all' && ' → ' + run.tag_name}</h3>
        <p className="fx-sub">{run === 'all' ? '按档案与标签组合计数。不同规则命中同一个标签时只补一次。' : run.summary}</p>
        <Matches plan={plan} hint={hint} />
      </div> : <div className="ar-list">
        <p className="fx-sub">仅按本机索引补充标签，不读取正文，不调用云端 API。停用或删除规则会保留已有标签。</p>
        {!rules && !error && <p role="status">正在读取规则…</p>}
        {rules?.length === 0 && <div className="ar-empty">
          <Tag size={26} /><h3>让新档案自动带上标签</h3>
          <p>例如，给「财务」目录下文件名含「报表」的表格添加「待核对」。</p>
        </div>}
        {rules?.map(item => <article key={item.id}>
          <div className="ar-line">
            <h3>{item.name}</h3>
            <span className="ar-badge"><Tag size={13} style={{ color: item.tag_color }} />{item.tag_name}</span>
            <button role="switch" aria-label={'启用 ' + item.name} className="ar-switch" aria-checked={item.enabled}
              disabled={busy} onClick={() => void perform(async () => {
                upsert(await send<Rule>('/' + item.id, { enabled: !item.enabled }, 'PATCH'))
              })}>{item.enabled ? '已启用' : '已停用'}<i /></button>
          </div>
          <p>{item.summary}</p>
          <div className="ar-line">
            <small className="fx-sub">{item.last_run_at
              ? formatRelativeTime(item.last_run_at) + (item.last_mount_id ? ' 扫描' : ' 运行') + ' · 命中 ' + item.last_matched + '，补标 ' + item.last_added
              : '尚未运行'}</small>
            <div className="ar-actions">
              <button className="fx-btn" disabled={busy} onClick={() => edit(item)}><Pencil size={14} />编辑</button>
              <button className="fx-btn fx-icon" aria-label={'删除 ' + item.name} disabled={busy} onClick={() => setRemove(item)}><Trash2 size={15} /></button>
              <button className="fx-btn fx-outline" disabled={busy || !item.enabled} onClick={() => { reset(); setRun(item) }}><Play size={13} />立即运行</button>
            </div>
          </div>
          {remove?.id === item.id && <div className="ar-line ar-confirm">
            <span>删除这条规则？已有标签会保留。</span>
            <div className="ar-actions"><button className="fx-btn" disabled={busy} onClick={() => setRemove(undefined)}>取消</button>
              <button className="fx-btn fx-main" disabled={busy} onClick={() => void perform(async () => {
                await send('/' + item.id, undefined, 'DELETE')
                setRules(rules.filter(other => other.id !== item.id))
                setRemove(undefined)
                onUpdate()
              })}>确认删除</button></div>
          </div>}
        </article>)}
      </div>}
    </div>
    {error && <div role="alert" className="fx-error">{error}</div>}
    {draft && !error && (hint || warning || !draft.name.trim()) &&
      <div className="ar-guide">{hint || warning || '请填写规则名称'}</div>}
    <footer className="fx-footer">
      {busy && <Loader2 size={15} className="animate-spin" />}
      {draft || run ? <>
        <button className="fx-btn" disabled={busy || !!warning} onClick={() => {
          setPlan(undefined); setError(''); setHint(''); setRetry(v => v + 1)
          document.querySelector('.ar-matches')?.scrollIntoView({ block: 'start' })
        }}>预览命中</button>
        {draft && <button className="fx-btn fx-outline" disabled={!canSave || busy} onClick={() => save(false)}>保存规则</button>}
        <button className="fx-btn fx-main" disabled={!canApply || busy} onClick={() => save(true)}>
          {draft ? '保存并补标' : '确认补标'} {plan?.new_assignments ?? 0}
        </button>
      </> : <>
        <button className="fx-btn" disabled={busy || !enabled} onClick={() => { reset(); setRun('all') }}>运行全部启用规则 ({enabled})</button>
        <button data-initial className="fx-btn fx-main" disabled={busy || !rules} onClick={() => edit()}><Plus size={15} />新建规则</button>
      </>}
    </footer>
  </Dialog>
}
