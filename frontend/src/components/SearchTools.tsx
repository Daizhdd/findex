import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Bookmark, Check, Database, FileSearch, Loader2, Plus, Search, Trash2, X } from 'lucide-react'
import { entryScope, request, type BatchReceipt } from '../api'
import type { OverviewData } from '../types'
import { formatBytes } from '../utils'
import { buildActiveFilterChips } from './entryFiltersModel'
import { Dialog } from './Dialog'
import './searchTools.css'

import { type SearchState, type Saved, unpack, scopeLabel } from './searchState'
type Documents = {
  mounts: {id: number; name: string; enabled: number; indexed: number; eligible: number; processed: number; bytes: number; skipped_reasons:Record<string,number>}[]
  job: {mount_id: number; status: string; message: string; processed: number; total: number} | null
}
const methods = ['综合','正文','文件名','标签','备注','摘要']
const skipLabel:Record<string,string> = {
  protected:'受保护或敏感', changed:'已变化，请先同步目录', oversize:'PDF 超过 24 MiB',
  no_pdf:'未安装 PDF 解析器', binary:'二进制内容', empty:'未提取到文字', unreadable:'读取失败',
}
const prefix = /^(正文|文件名|标签|备注|摘要)[:：]\s*/
const tabs = [['find', '搜索范围', Search], ['saved', '常用搜索', Bookmark], ['index', '正文索引', Database]] as const
type Tab = typeof tabs[number][0]

export function SearchTools({ state, data, initial, onClose, onApply, onSaved }: {
  state: SearchState; data: OverviewData; initial: Tab; onSaved: (items: Saved[]) => void; onClose: () => void; onApply: (s: SearchState) => void
}) {
  const [tab,setTab] = useState<Tab>(initial)
  const [mode,setMode] = useState(state.search.match(prefix)?.[1] ?? '综合')
  const [term,setTerm] = useState(state.search.replace(prefix,''))
  const [name,setName] = useState('')
  const [saved,setSaved] = useState<Saved[]>([])
  const [docs,setDocs] = useState<Documents>()
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')
  const [confirm,setConfirm] = useState<number>()
  const running = docs?.job?.status === 'running'
  const query = (mode === '综合' ? '' : mode + ':') + term.trim()
  const canUse = mode === '综合' || !!term.trim()
  const chips = buildActiveFilterChips(state.filters)
  const ready = docs?.mounts.reduce((total,m)=>total+(m.enabled ? m.indexed : 0),0) ?? 0
  const version = useRef(0)
  async function refresh() {
    const rev = ++version.current
    const next = await request<Documents>('/api/search/documents')
    if (rev === version.current) setDocs(next)
  }
  async function reloadSaved() {
    const next = await request<Saved[]>('/api/search/saved')
    setSaved(next)
    onSaved(next)
  }
  async function run(fn:()=>Promise<void>) {
    setBusy(true); setError(''); setNotice('')
    try { await fn() }
    catch (err) { setError(err instanceof Error ? err.message : '操作失败') }
    finally { setBusy(false) }
  }
  useEffect(()=>{ void run(async()=>{ await Promise.all([refresh(),reloadSaved()]) }) },[])
  useEffect(()=>{
    if (!running) return
    const timer = window.setTimeout(()=>void refresh().catch(()=>setError('进度读取失败，请重新打开搜索工具')),900)
    return ()=>clearTimeout(timer)
  },[docs,running])
  function change(next:Tab) { setTab(next); setConfirm(undefined); setError(''); setNotice('') }
  function index(path: string, method='POST') {
    void run(async()=>{
      await request('/api/search/documents/'+path,{method})
      setConfirm(undefined); await refresh()
    })
  }
  function save() {
    void run(async()=>{
      const params = { ...entryScope(state.nav,query,state.filters), sort_by:state.sortBy,sort_dir:state.sortDir }
      await request('/api/search/saved',{method:'POST',body:JSON.stringify({name:name.trim(),params})})
      await reloadSaved(); setName(''); change('saved'); setNotice('已保存搜索，打开时会重新查询当前索引')
    })
  }
  const apply = ()=>onApply({...state, search:query})
  return <Dialog kind="search-tools" label="搜索工具" onClose={onClose}>
    <header className="fx-header"><h2 className="font-semibold text-base">搜索工具</h2>
      <button className="fx-btn" aria-label="关闭搜索工具" onClick={onClose}><X size={17}/></button></header>
    <nav className="st-tabs">{tabs.map(([id,label,Icon])=><button key={id} aria-pressed={tab===id} onClick={()=>change(id)}>
      <Icon size={15}/>{label}{id==='index' && running && <Loader2 size={13} className="animate-spin"/>}</button>)}</nav>
    <div className="st-body" key={tab}>
      {tab==='find' && <>
        <div className="st-modes">{methods.map(m=><button key={m} className="fx-btn fx-outline" aria-pressed={m===mode} onClick={()=>setMode(m)}>{m}</button>)}</div>
        <div className="st-search"><Search size={17}/><input aria-label="搜索关键词" value={term} onChange={e=>setTerm(e.target.value)}
          onKeyDown={e=>{if(e.key==='Enter' && !e.nativeEvent.isComposing && canUse) apply()}}
          placeholder={mode === '综合' ? '文件名、路径、拼音、标签、备注、摘要' : '多个词用空格分隔，完整短语加英文双引号'}/></div>
        <p className="break-all">当前范围 · {scopeLabel(state.nav,data)}{chips.map(c=>'  /  '+c.prefix+' '+c.text).join('')}</p>
        <button className="st-hint" onClick={()=>change('index')}>
          <FileSearch size={23}/><span><b>{ready ? '可搜索 '+ready.toLocaleString()+' 份正文' : '记得内容，忘了文件名？'}</b>
          <small>{ready ? '管理索引、补齐新文件或重试未读取的文档' : '按目录开启本机正文索引，无需调用 AI'}</small></span><ArrowRight size={16}/>
        </button>
        <h3>保存为常用搜索</h3>
        <p>名称、关键词、范围、筛选和排序保存在本机。不会自动记录搜索历史。</p>
        <div className="st-line"><input className="fx-field min-w-0 flex-1" maxLength={60} aria-label="搜索名称" placeholder="例如，待复核的合同" value={name} onChange={e=>setName(e.target.value)}/>
          <button className="fx-btn fx-outline" disabled={busy || !canUse || !name.trim()} onClick={save}><Bookmark size={14}/>保存搜索</button></div>
      </>}
      {tab==='saved' && <>
        {!saved.length && <div className="st-empty"><Bookmark size={26}/><h3>还没有常用搜索</h3><p>常用的筛选组合可以保存下来，下次一键打开。</p></div>}
        {saved.map(item=>{
          const s = unpack(item.params), label=scopeLabel(s.nav,data)
          return <div key={item.id} className="st-line st-rule">
            <button className="st-open" disabled={!label} onClick={()=>onApply(s)}><b>{item.name}</b>
              <small>{[label ?? '原范围已移除', s.search,...buildActiveFilterChips(s.filters).map(c=>c.prefix+' '+c.text)].filter(Boolean).join(' · ')}</small></button>
            <button className="fx-btn" disabled={busy} aria-label={'删除搜索 '+item.name} onClick={()=>{
              if (window.confirm('移除常用搜索「'+item.name+'」？原文件与索引不受影响。')) void run(async()=>{await request('/api/search/saved/'+item.id,{method:'DELETE'}); await reloadSaved()})
            }}><Trash2 size={15}/></button>
          </div>
        })}
      </>}
      {tab==='index' && <>
        <h3>在本机搜索文档内容</h3>
        <p>支持 TXT、Markdown、CSV、TSV、Word、Excel、PPT 和 PDF。每份提取最多 2 万字，PDF 最多前 5 页。摘录以明文保存在本地索引，每个目录最多 64 MiB，不发送给模型。</p>
        <p>手动更新。重新扫描后，已变化的摘录会失效，点「更新索引」补齐。敏感文件、加密文档和无法提取的内容会跳过。</p>
        {docs?.mounts.map(m=>{
          const job = docs.job?.mount_id===m.id ? docs.job : null
          const skipped = m.processed - m.indexed
          return <section key={m.id} className="st-rule">
            <div className="st-line"><div className="min-w-0 flex-1">
              <b>{m.name}{!m.enabled && ' · 已停用'}</b>
              <small className="truncate" title={data.mounts.find(x=>x.id===m.id)?.path}>{data.mounts.find(x=>x.id===m.id)?.path}</small>
            </div>
            {job?.status==='running' ? <button className="fx-btn fx-outline" disabled={busy} onClick={()=>index('cancel')}>停止</button> :
              <button className="fx-btn fx-outline" disabled={busy || running || !m.enabled || m.processed>=m.eligible}
                onClick={()=>setConfirm(m.id)}>{m.processed===m.eligible && m.eligible ? '已处理' : m.processed ? '更新索引' : '建立索引'}</button>}
            </div>
            <div className="st-line"><small className="flex-1">可搜索 {m.indexed} · 待处理 {m.eligible-m.processed} · 跳过 {skipped} · {formatBytes(m.bytes)}</small>
              {!!skipped && <button disabled={busy||running||!m.enabled} className="fx-btn" onClick={()=>index(m.id+'?retry=true')}>重试</button>}
              {!!m.processed && <button className="fx-btn" disabled={busy||running} onClick={()=>{
                if(window.confirm('清除「'+m.name+'」的正文索引？原文件、标签和手工备注均保留。')) index(String(m.id),'DELETE')
              }}>清除摘录</button>}</div>
            {!!skipped && <p>{Object.entries(m.skipped_reasons).map(([code,n])=>(skipLabel[code] ?? code)+' '+n+' 项').join(' · ')}</p>}
            {confirm===m.id && <div className="st-hint"><span>为此目录保存本地明文摘录？请确认不含不宜索引的资料。</span>
              <button className="fx-btn" onClick={()=>setConfirm(undefined)}>取消</button>
              <button className="fx-btn fx-main" disabled={busy} onClick={()=>index(String(m.id))}>确认建立</button></div>}
            {job && <div role="status"><p>{job.message} · {job.processed} / {job.total}</p>
              {running && <progress className="w-full" max={job.total||1} value={job.processed}/>}</div>}
          </section>
        })}
      </>}
    </div>
    {error && <div role="alert" className="fx-error">{error}</div>}
    {notice && <p role="status" className="px-5 py-2 text-[var(--forest)]">{notice}</p>}
    <footer className="fx-footer"><span className="fx-sub">{tab==='index' ? '关闭面板后任务继续运行' : '只在本机保存'}</span>
      {tab==='find' ? <button className="fx-btn fx-main" disabled={!canUse} onClick={apply}><Search size={15}/>应用搜索</button> :
        <button className="fx-btn fx-main" onClick={()=>{if(tab==='index') setMode('正文'); change('find')}}>
          {tab==='index' ? <><Search size={15}/>搜索正文</> : <><Plus size={15}/>新建搜索</>}</button>}</footer>
  </Dialog>
}

type Plan = { total:number; changed:number; existing:number; revision:string; examples:{name:string;before:string;after:string}[] }
export function NoteDialog({ids,onClose,onDone}:{ids:number[];onClose:()=>void;onDone:(r:BatchReceipt)=>void}) {
  const [mode,setMode]=useState<'append'|'replace'>('append')
  const [note,setNote]=useState('')
  const [busy,setBusy]=useState(false)
  const [plan,setPlan]=useState<Plan>()
  const [error,setError]=useState('')
  async function submit(){
    setBusy(true);setError('')
    const init={method:'POST',body:JSON.stringify({entry_ids:ids,note,mode,revision:plan?.revision})}
    try {
      if(plan) onDone(await request<BatchReceipt>('/api/entries/batch/notes',init))
      else setPlan(await request<Plan>('/api/entries/batch/notes/preview',init))
    } catch(e){setError(e instanceof Error ? e.message : '无法写入备注');setPlan(undefined)}
    finally{setBusy(false)}
  }
  return <Dialog kind="form" label="批量备注" onClose={onClose} locked={busy}>
    <header className="fx-header"><h2 className="font-semibold">批量备注 · {ids.length} 项</h2><button className="fx-btn" disabled={busy} onClick={onClose} aria-label="关闭批量备注"><X size={16}/></button></header>
    <div className="st-body">
      <div className="st-modes">{(['append','replace'] as const).map(m=><button className="fx-btn fx-outline" key={m} disabled={busy} aria-pressed={mode===m}
        onClick={()=>{setMode(m);setPlan(undefined)}}>{m==='append'?'追加备注':'覆盖备注'}</button>)}</div>
      <textarea disabled={busy} aria-label="备注内容" rows={4} className="fx-field w-full mt-3" placeholder={mode==='append'?'已有相同内容时跳过':'留空将清空原备注'} maxLength={4000} value={note}
        onChange={e=>{setNote(e.target.value);setPlan(undefined)}}/>
      <p>只编辑索引备注。写入后 60 秒内可用 Ctrl + Z 撤销最近一批。</p>
      {plan && <><h3>将修改 {plan.changed} 项 · 跳过 {ids.length-plan.changed} 项</h3>
        {mode==='replace' && !!plan.existing && <p className="st-danger">{note.trim()?'覆盖':'清空'}已有备注 {plan.existing} 项，请核对以下样例。</p>}
        {plan.examples.map((x,i)=><section className="st-rule" key={i}><b>{x.name}</b>
          {x.before && <small className="line-through">{x.before}</small>}<p className="whitespace-pre-wrap">{x.after||'（清空）'}</p></section>)}</>}
      {error && <p className="st-danger" role="alert">{error}</p>}
    </div>
    <footer className="fx-footer"><button className="fx-btn" disabled={busy} onClick={onClose}>取消</button>
      <button className="fx-btn fx-main" disabled={busy || (mode==='append'&&!note.trim()) || plan?.changed===0} onClick={submit}>
        {busy?<Loader2 size={15} className="animate-spin"/>:plan?<Check size={15}/>:null}
        {plan?'确认'+(mode==='append'?'追加':note.trim()?'覆盖':'清空')+' '+plan.changed+' 项':'预览变更'}</button></footer>
  </Dialog>
}
