import { useEffect, useState } from 'react'
import { ArrowRight, Check, CheckCheck, ChevronRight, CircleStop, History, Loader2, RefreshCw, RotateCcw, Settings2, ShieldCheck, Sparkles, X } from 'lucide-react'
import { request } from '../api'
import type { EntryItem, MountItem } from '../types'
import { Dialog } from './Dialog'
import './assistant.css'

type Profile = {
  provider: 'ollama' | 'openai'; endpoint: string; model: string; automatic: boolean; threshold: number
  batch_limit: number; daily_limit: number; rpm: number; policies: Record<number, string>
}
type Run = { id: number; model: string; spent: number; message: string; created: number; status: string }
type Settings = { profile: Profile; has_key: boolean; history: Run[]; today: number }
type Suggestion = { name: string; confidence: number; state: string }
type Item = { entry_id: number; name: string; kind: string; cached: boolean }
type Batch = Run & { input_tokens: number | null; output_tokens: number | null; items: (Item & { current: boolean; status: string; summary: string; error: string; tags: Suggestion[] })[] }
type Estimate = { items: (Item & { tokens: number; document: string })[]; profile: Profile; skipped: { entry_id: number; reason: string }[]; allowed: boolean; tokens: number; available: number; token: string }
type Props = { ids: number[]; entries: EntryItem[]; mounts: MountItem[]; onClose: () => void }
const tabs = [['plan', '整理文件', Sparkles], ['history', '任务记录', History], ['settings', '模型与隐私', Settings2]] as const
const states: Record<string,string> = { running: '整理中', stopped: '已停止', completed: '已结束', pending: '等待分析',
  skipped: '已跳过', failed: '失败', done: '完成', stale: '文件已变更', reverted: '已撤销', existing: '已有', accepted: '已采纳', rejected: '已忽略' }
const kinds: Record<string,string> = { text: '文本摘录', project: '工程清单', office: '文档摘录', zip: '压缩包目录', image: '图像参数', metadata: '仅元信息', pdf: 'PDF 摘录' }
const count = (n: number) => n.toLocaleString('zh-CN')
const when = (r: Run) => new Date(r.created * 1000).toLocaleString('zh-CN', { month:'short', day:'numeric', hour:'2-digit', minute:'2-digit' })
const post = <T,>(path: string, data?: unknown) => request<T>('/api/ai/' + path, { method: 'POST', body: JSON.stringify(data) })
const presets = [
  { name: 'DeepSeek', endpoint: 'https://api.deepseek.com', model: 'deepseek-flash' },
  { name: 'OpenAI', endpoint: 'https://api.openai.com/v1', model: 'gpt-4.1-mini' },
  { name: '自定义兼容 API', endpoint: '', model: '' },
  { name: 'Ollama · 可选', endpoint: 'http://127.0.0.1:11434', model: 'qwen3:4b' },
]
const presetFor = (p: Profile) => p.provider === 'ollama' ? presets[3] : presets.find(x => x.endpoint === p.endpoint) ?? presets[2]

export function AssistantModal({ ids, entries, mounts, onClose }: Props) {
  const [tab, setTab] = useState<'plan' | 'settings' | 'history'>('plan')
  const [selection, select] = useState(ids)
  const [settings, setSettings] = useState<Settings>()
  const [more, setMore] = useState(false)
  const [draft, setDraft] = useState<Profile>()
  const [key, setKey] = useState<string>()
  const [models, setModels] = useState<string[]>([])
  const [estimate, setEstimate] = useState<Estimate>()
  const [batch, setBatch] = useState<Batch>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const profile = settings?.profile
  const dirty = key !== undefined || JSON.stringify(profile) !== JSON.stringify(draft)
  const names = new Map(entries.map(e => [e.id, e.name]))
  const running = batch?.status === 'running'
  const finished = batch?.items.filter(i => i.status !== 'pending').length ?? 0
  const suggestions = batch?.items.reduce((n,i) => n + (i.current ? i.tags.filter(t => t.state === 'pending').length : 0), 0) ?? 0
  const retry = batch?.items.filter(i => ['failed','skipped'].includes(i.status)).map(i => i.entry_id) ?? []

  async function perform(action: () => Promise<void>) {
    setBusy(true); setError(''); setNotice('')
    try { await action() }
    catch (e) { setError(e instanceof Error ? e.message : '操作失败，请重试') }
    finally { setBusy(false) }
  }
  function choose(ids: number[]) {
    select(ids); setEstimate(undefined); setError(''); setNotice(''); setTab('plan')
  }
  async function refresh() {
    const data = await request<Settings>('/api/ai/settings')
    setSettings(data)
    setMore(data.history.length === 30)
    return data
  }
  async function openRun(id: number) {
    setBatch(await request<Batch>('/api/ai/batches/' + id))
    setTab('history')
  }
  useEffect(() => {
    void perform(async () => {
      const s = await refresh()
      setDraft(s.profile)
      if (s.history[0]?.status === 'running') await openRun(s.history[0].id)
      else if (!s.history.length && !Object.keys(s.profile.policies).length) setTab('settings')
    })
  }, [])
  useEffect(() => {
    if (!running || !batch) return
    const url = '/api/ai/batches/' + batch.id
    let closed = false, timer = 0
    const events = new EventSource(url + '/events')
    function receive(value: Batch) {
      if (closed) return
      setBatch(value)
      if (value.status !== 'running') {
        events.close()
        window.clearInterval(timer)
        void refresh().catch(() => setError('无法更新任务记录'))
      }
    }
    events.onmessage = e => receive(JSON.parse(e.data))
    events.onerror = () => {
      events.close()
      timer = window.setInterval(() => void request<Batch>(url).then(receive).catch(() => setError('正在重新连接…')), 2000)
    }
    return () => { closed = true; events.close(); window.clearInterval(timer) }
  }, [batch?.id, running])

  function update(patch: Partial<Profile>) {
    setDraft(d => d && ({ ...d, ...patch })); setEstimate(undefined); setNotice('')
  }
  function save(test: boolean) {
    void perform(async () => {
      const s = await request<Settings>('/api/ai/settings', { method: 'PUT', body: JSON.stringify({ profile: draft, key }) })
      setSettings(s); setDraft(s.profile); setKey(undefined); setEstimate(undefined)
      if (test) {
        const result = await post<{models: string[]}>('models')
        setModels(result.models)
        setNotice(result.models.length ? '连接成功，请在模型列表中选择并保存。' : '已连接，未找到模型。')
      } else { setNotice('设置已保存'); setTab('plan') }
    })
  }
  function action(path: string, body?: unknown) {
    if (!batch) return
    void perform(async () => {
      await post('batches/' + batch.id + '/' + path, body)
      await openRun(batch.id); await refresh()
      if (path === 'cancel') setNotice('已停止派发，正在等待当前请求结束。')
    })
  }

  return <Dialog kind="assistant" label="智能整理" onClose={onClose}>
    <header className="fx-header">
      <h2 className="flex items-center gap-2 text-[16px] font-semibold"><Sparkles size={19} className="text-[var(--forest)]"/>智能整理</h2>
      <button className="fx-btn" onClick={onClose} aria-label="关闭智能整理"><X size={18}/></button>
    </header>
    <nav className="ai-tabs">{tabs.map(([id,label,Icon]) =>
      <button key={id} disabled={busy} aria-pressed={tab === id} onClick={() => {
        setTab(id); setNotice(''); setError('')
        if (id === 'history' && !running) { setBatch(undefined); void perform(async () => { await refresh() }) }
      }}><Icon size={15}/>{label}{id === 'history' && running && <Loader2 size={13} className="animate-spin"/>}</button>)}</nav>
    <div className="ai-scroll" key={tab + (batch?.id ?? '')}>
      {tab === 'plan' && profile && <>
        <div className="ai-callout">
          <ShieldCheck size={22}/>
          <div className="flex-1"><b>{presetFor(profile).name} · {profile.model}</b>
            <p>{profile.endpoint} · {profile.automatic ? '自动采纳置信度 ≥ ' + Math.round(profile.threshold*100) + '% 的标签' : '标签由你确认后生效'}</p>
            <p>摘要保存在索引中，不覆盖备注。预估只在本机执行。</p>
          </div>
          <button className="fx-btn fx-outline" onClick={() => setTab('settings')}>更改</button>
        </div>
        {dirty && <p role="alert">模型设置尚未保存，请先到「模型与隐私」保存。</p>}
        <div className="ai-row"><h3>{estimate ? '核对分析范围' : '选择要整理的文件'}</h3>
          <div className="flex gap-1">
            {entries.length > 0 && <button className="fx-btn" disabled={busy} onClick={() => choose(entries.slice(0,200).map(e => e.id))}>选中当前{entries.length > 200 ? '前 200 项' : '列表'}</button>}
            {!!selection.length && <button className="fx-btn" disabled={busy} onClick={() => choose([])}>清空</button>}
          </div></div>
        {estimate && <div className="ai-metrics">
          <span>可分析 <b>{estimate.items.length} 项</b></span><span>可复用 <b>{estimate.items.filter(i => i.cached).length} 项</b></span>
          <span>预估预算 <b>{count(estimate.tokens)} tokens</b></span>
          <span>可用 <b>{count(estimate.available)}</b></span>
        </div>}
        {estimate && estimate.tokens > estimate.available && <p role="alert">预计超出预算，请减少文件或调整上限。</p>}
        {estimate && estimate.skipped.length > 0 && <p>已跳过 {estimate.skipped.length} 项。<button className="underline" onClick={() => setTab('settings')}>检查目录权限</button></p>}
        {estimate && !!estimate.tokens && profile.provider === 'openai' && <p className="ai-warning">确认后会将未缓存的内容发送至 {estimate.profile.endpoint}，可能产生 API 费用。点击文件名检查脱敏结果。</p>}
        {selection.length > 200 && <p role="alert">每批最多 200 项。<button className="underline" onClick={() => choose(selection.slice(0,200))}>仅保留前 200 项</button></p>}
        {!selection.length && !entries.length && <p className="ai-empty">当前没有可选文件，请先挂载目录或调整筛选条件。</p>}
        {!selection.length && entries.slice(0,200).map(e => <button key={e.id} className="ai-line" onClick={() => choose([e.id])}>
          <span>{e.name}</span><small>{e.mount_name}</small><ChevronRight size={15}/></button>)}
        {selection.slice(0,200).map(id => {
          const item = estimate?.items.find(i => i.entry_id === id)
          const skip = estimate?.skipped.find(i => i.entry_id === id)
          return <div key={id} className="ai-line">
            {item ? <details className="flex-1 min-w-0"><summary className="cursor-pointer">{item.name}</summary>
              <pre className="my-2 max-h-44 overflow-auto whitespace-pre-wrap break-all text-xs">{item.document}</pre>
            </details> : <span>{names.get(id) ?? '#' + id}</span>}
            {skip && <small className="text-[var(--amber)]">{skip.reason}</small>}
            {item && <small>{kinds[item.kind]} · {item.cached ? '复用结果' : count(item.tokens) + ' tokens'}</small>}
            <button className="fx-btn" disabled={busy} aria-label={'移除 ' + names.get(id)} onClick={() => choose(selection.filter(n => n !== id))}><X size={15}/></button>
          </div>
        })}
      </>}
      {tab === 'settings' && draft && <fieldset className="ai-form" disabled={busy || running}>
        <h3>连接 API</h3>
        <p>选择服务商并填写其 API 密钥，无需安装本地模型。调用费用由服务商收取。检测连接只请求模型列表。</p>
        <div className="ai-grid">
          <label>服务商<select value={presetFor(draft).name} onChange={e => {
            const preset = presets.find(x => x.name === e.target.value)!
            setModels([]); setKey(undefined)
            update({ provider: preset === presets[3] ? 'ollama' : 'openai', endpoint: preset.endpoint, model: preset.model || 'default', policies: {} })
          }}>{presets.map(p => <option key={p.name}>{p.name}</option>)}</select></label>
          <label>服务根地址<input placeholder="https://example.com/v1" value={draft.endpoint} onChange={e => { setModels([]); setKey(undefined); update({endpoint:e.target.value, policies:{}}) }}/></label>
          <label>模型名称<input list="ai-models" autoComplete="off" value={draft.model} onChange={e => update({model:e.target.value})}/></label>
          <datalist id="ai-models">{models.map(m => <option key={m} value={m}/>)}</datalist>
          {draft.provider === 'openai' && <label>API 密钥 · Windows 本机加密<input type="password" autoComplete="new-password" value={key ?? ''} placeholder={settings?.has_key && profile?.endpoint === draft.endpoint ? '已配置，留空保留' : '粘贴服务商提供的 API Key'} onChange={e => setKey(e.target.value || undefined)}/></label>}
        </div>
        <div className="flex gap-2 flex-wrap">
          <button className="fx-btn fx-outline" disabled={!draft.endpoint.trim() || !draft.model.trim()} onClick={() => save(true)}><RefreshCw size={14}/>保存并检测模型</button>
          {settings?.has_key && profile?.endpoint === draft.endpoint && <button className="fx-btn" onClick={() => setKey('')}>{key === '' ? '保存后移除本机密钥' : '移除本机密钥'}</button>}
          {models.slice(0,8).map(m => <button key={m} className="fx-btn fx-outline" aria-pressed={draft.model === m} onClick={() => update({model:m})}>{m}</button>)}
        </div>
        <h3>目录访问权限</h3>
        <p>按目录授权，默认不发送。元信息包含文件名、类型和大小。发送摘录前可查看实际内容。更换服务地址后需重新授权。</p>
        {!mounts.length && <p>挂载目录后可分别设置权限。</p>}
        {mounts.map(m => <label key={m.id} className="ai-line"><span title={m.path}>{m.name}<small className="block truncate">{m.path}</small></span>
          <select aria-label={m.name + ' 访问权限'} value={draft.policies[m.id] ?? 'off'} onChange={e => update({policies:{...draft.policies,[m.id]:e.target.value}})}>
            <option value="off">禁止分析</option>{draft.provider === 'ollama' && <option value="local_only">仅本机分析</option>}<option value="metadata_only">允许发送元信息</option><option value="allow_remote">允许发送摘录</option>
          </select></label>)}
        <h3>预算与采纳</h3>
        <p>按输入字节和输出预留量估算，每次请求含重试均计入预算。今日已预留 {count(settings?.today ?? 0)} tokens。</p>
        <div className="ai-grid budget">
          {([['batch_limit','单批上限'],['daily_limit','每日上限'],['rpm','每分钟请求']] as const).map(([k,label]) =>
            <label key={k}>{label}<input type="number" min={k === 'rpm' ? 1 : 1000} value={draft[k]} onChange={e => update({[k]:Number(e.target.value)})}/></label>)}
        </div>
        <label className="flex gap-2 items-center"><input type="checkbox" checked={draft.automatic} onChange={e => update({automatic:e.target.checked})}/>自动采纳高置信度标签</label>
        {draft.automatic && <label>置信度下限 {Math.round(draft.threshold*100)}% <input type="range" min="70" max="100" value={Math.round(draft.threshold*100)} onChange={e => update({threshold:Number(e.target.value)/100})}/></label>}
      </fieldset>}
      {tab === 'history' && !batch && <>
        {!settings?.history.length && <p className="ai-empty">还没有整理记录。选中文件并预估后即可开始。</p>}
        {settings?.history.map(r => <button className="ai-line" key={r.id} onClick={() => void perform(() => openRun(r.id))}>
          <span>#{r.id} · {r.model}<small className="block">{when(r)} · {count(r.spent)} tokens</small></span>{states[r.status]}<ChevronRight size={15}/></button>)}
        {settings && more && <button className="fx-btn fx-outline mt-3" disabled={busy} onClick={() => void perform(async () => {
          const older = await request<Run[]>('/api/ai/history?before=' + settings.history.at(-1)?.id)
          setSettings({...settings, history: [...settings.history, ...older]})
          setMore(older.length === 30)
        })}>更早的任务</button>}
      </>}
      {tab === 'history' && batch && <>
        <div className="ai-row"><h3>#{batch.id} · {batch.model}</h3><span>{states[batch.status]} · {finished} / {batch.items.length}</span></div>
        <progress max={batch.items.length || 1} value={finished}/>
        <p>{when(batch)} · 预留 {count(batch.spent)} tokens · {suggestions} 个待确认标签</p>
        {batch.input_tokens != null && batch.output_tokens != null && <p>服务商回报 · 输入 {count(batch.input_tokens)} · 输出 {count(batch.output_tokens)} tokens</p>}
        {batch.message && <p role="status">{batch.message}</p>}
        {batch.items.map(i => <article key={i.entry_id}>
          <div className="ai-row"><b>{i.name}</b><small>{kinds[i.kind]} · {i.cached ? '缓存' : states[i.status]}</small></div>
          {i.status === 'done' && <p>{i.summary}</p>}
          {i.error && <p role="alert">{i.error}</p>}
          {i.status === 'done' && !i.current && <small>已有更新的摘要</small>}
          {i.current && <div className="flex flex-wrap gap-2">{i.tags.map(tag => <span className="ai-chip" key={tag.name}>
            {tag.name} <small>{Math.round(tag.confidence*100)}%</small>
            {tag.state === 'pending' ? [true,false].map(accept => <button key={String(accept)}
              disabled={busy || running} aria-label={(accept ? '采纳 ' : '忽略 ') + tag.name}
              onClick={() => action('decision', {entry_id:i.entry_id, name:tag.name, accept})}>
              {accept ? <Check size={14}/> : <X size={14}/>}</button>) : states[tag.state]}
          </span>)}</div>}
        </article>)}
      </>}
    </div>
    {(error || notice || busy) && <div className="ai-status" role={error ? 'alert' : 'status'}>{busy ? '正在处理…' : error || notice}</div>}
    <footer className="fx-footer">
      {tab === 'plan' && <><span>已选 {selection.length} 项</span>
        {running ? <button className="fx-btn fx-main" onClick={() => setTab('history')}>查看进度</button> :
          estimate ? <button className="fx-btn fx-main" disabled={busy || !estimate.allowed || dirty} onClick={() => void perform(async () => {
            setEstimate(undefined)
            const result = await post<{id: number}>('batches',{token:estimate.token}); await openRun(result.id); await refresh()
          })}>确认分析 {estimate.items.length} 项<ArrowRight size={15}/></button> :
          <button className="fx-btn fx-main" disabled={busy || !selection.length || selection.length > 200 || dirty} onClick={() => void perform(async () => {
            const plan = await post<Estimate>('preview',{ids:selection})
            if (JSON.stringify(plan.profile) !== JSON.stringify(profile)) throw new Error('设置已改变，请重新打开智能整理')
            setEstimate(plan)
          })}>
            预估用量<ArrowRight size={15}/></button>}</>}
      {tab === 'settings' && <><span>{running ? '任务结束后可更改设置' : '设置只保存在本机'}</span><button disabled={busy || running || !draft?.model.trim() || !draft.endpoint.trim()} className="fx-btn fx-main" onClick={() => save(false)}>保存设置</button></>}
      {tab === 'history' && (running ? <><span>关闭面板后任务继续运行</span><button className="fx-btn fx-outline" onClick={() => action('cancel')}><CircleStop size={15}/>停止任务</button></> :
        <><button className="fx-btn" onClick={() => batch ? setBatch(undefined) : setTab('plan')}>{batch ? '全部记录' : '整理文件'}</button>
          {batch && batch.status !== 'reverted' && <div className="flex flex-wrap gap-1">
            <button className="fx-btn" disabled={busy} onClick={() => { if (window.confirm('撤销本批摘要和本批新增的标签关联？手工备注与其他标签会保留。')) action('rollback') }}><RotateCcw size={14}/>撤销本批</button>
            {!!retry.length && <button className="fx-btn fx-outline" onClick={() => choose(retry)}>重试 {retry.length} 项</button>}
            {!!suggestions && <button disabled={busy} className="fx-btn fx-main" onClick={() => action('decision',{accept:true})}><CheckCheck size={15}/>全部采纳 ({suggestions})</button>}
          </div>}</>)}
    </footer>
  </Dialog>
}
