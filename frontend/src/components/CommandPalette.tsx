import { useEffect, useRef, useState } from 'react'
import {
  Activity, ArchiveRestore, Bookmark, Bot, ChartPie, CornerDownLeft, FileSearch, FileText,
  Folder, Folders, History, Library, ListFilter, Loader2, Moon, Search, Sparkles, Star,
  Sun, Tag, X, type LucideIcon,
} from 'lucide-react'
import { api } from '../api'
import type { EntryItem, NavSection, OverviewData } from '../types'
import { Dialog } from './Dialog'
import { scopeLabel, unpack, type Saved, type SearchState } from './searchState'
import './commandPalette.css'

type Action = 'rules' | 'tags' | 'search' | 'index' | 'saved' | 'transfer' | 'missing' | 'ai' | 'agent' | 'discovery' | 'theme'
type Props = {
  data: OverviewData | null
  saved: Saved[]
  theme: 'light' | 'dark'
  sortBy: string
  sortDir: string
  onClose: () => void
  onExecute: () => void
  onApply: (state: SearchState) => void
  onNavigate: (nav: NavSection, query?: string, id?: number) => void
  actions: Record<Action, () => void>
}
type Choice = { group: string; label: string; icon: LucideIcon; run: () => void; detail?: string }

// Prefer full matches, then allow gaps within a keyword (e.g. "vrsn", "版本对比").
function score(text: string, query: string) {
  if (!query) return 0
  const haystack = text.normalize('NFKC').toLowerCase()
  if (haystack.startsWith(query)) return 3
  if (haystack.includes(query)) return 2
  let index = 0
  for (const part of query.replace(/\s/g, '')) {
    index = haystack.indexOf(part, index) + 1
    if (!index) return 0
  }
  return 1
}

export default function CommandPalette({
  data, saved, theme, onClose, onExecute, onApply, onNavigate, actions, sortBy, sortDir,
}: Props) {
  const [input, setInput] = useState('')
  const [index, setIndex] = useState(0)
  const [response, setResponse] = useState<{ query: string; items: EntryItem[]; failed?: boolean }>()
  const list = useRef<HTMLDivElement>(null)
  const enterPending = useRef(false)
  const query = input.trim()
  const needle = query.normalize('NFKC').toLowerCase()
  useEffect(() => {
    if (!query) return
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(() => {
      api.listEntries({ q: query, limit: 6, sort_by: sortBy, sort_dir: sortDir }, signal)
        .then(({ items }) => {
          if (signal.aborted) return
          if (enterPending.current && items.length) {
            onExecute()
            onNavigate({ type: 'all' }, query, items[0].id)
          } else setResponse({ query, items })
        })
        .catch(() => { if (!signal.aborted) setResponse({ query, items: [], failed: true }) })
    }, 175)
    return () => { clearTimeout(timer); controller.abort() }
  }, [query, sortBy, sortDir])

  const choices: Choice[] = []
  const core: [string, LucideIcon, string, () => void][] = [
    ['全部档案', Library, 'all files home', () => onNavigate({ type: 'all' })],
    ['星标收藏', Star, 'starred favorites', () => onNavigate({ type: 'starred' })],
    ['空间分析', ChartPie, 'space disk usage storage', () => onNavigate({ type: 'space' })],
    ['版本家族', History, '版本对比 历史 差异 version families diff compare', () => onNavigate({ type: 'versions' })],
    ['无损体检', Activity, 'health 重复 查重 duplicates', () => onNavigate({ type: 'health' })],
    ['自动打标规则', ListFilter, 'auto tag rules', actions.rules],
    ['标签库管理', Tag, 'manage tags library', actions.tags],
    ['搜索工具', Search, 'search tools', actions.search],
    ['正文索引', FileText, 'content index', actions.index],
    ['常用搜索', Bookmark, 'saved searches', actions.saved],
    ['备份与迁移', ArchiveRestore, 'backup restore transfer findexpack', actions.transfer],
    ['失联档案', FileSearch, 'missing recover 找回', actions.missing],
    ['智能整理', Sparkles, 'ai assistant 模型', actions.ai],
    ['Agent / MCP 操作台', Bot, 'agent mcp 提案', actions.agent],
    ['收纳本机资料', Folders, 'discovery intake 一键收纳', actions.discovery],
    [theme === 'light' ? '切换到深色主题' : '切换到浅色主题', theme === 'light' ? Moon : Sun, 'theme dark light 主题 明暗', actions.theme],
  ]
  const ranked = core.map(([label, icon, keywords, run]) => ({
    label, icon, run, group: '视图与工具', rank: score(label + ' ' + keywords, needle),
  })).filter(c => !needle || c.rank).sort((a, b) => b.rank - a.rank)
  choices.push(...ranked)
  const loading = query && response?.query !== query
  function addGroup(group: string, icon: LucideIcon, items: Omit<Choice, 'group' | 'icon'>[]) {
    const matches = items.map(item => ({ ...item, group, icon, rank: score(item.label + ' ' + (item.detail ?? ''), needle) }))
      .filter(item => !needle || item.rank).sort((a, b) => b.rank - a.rank)
    choices.push(...matches.slice(0, needle ? 30 : 8))
  }
  if (data) {
    addGroup('挂载目录', Folder, data.mounts.filter(m => m.enabled).map(m => ({
      label: m.name, detail: m.path, run: () => onNavigate({ type: 'mount', mountId: m.id }),
    })))
    addGroup('智能合集', Folders, data.collections.map(c => ({
      label: c.name, run: () => onNavigate({ type: 'collection', collectionId: c.id }),
    })))
    addGroup('标签', Tag, data.tags.map(t => ({
      label: t.name, run: () => onNavigate({ type: 'tag', tagId: t.id }),
    })))
    addGroup('常用搜索', Bookmark, saved.filter(s => scopeLabel(unpack(s.params).nav, data)).map(s => ({
      label: s.name, detail: s.params.q, run: () => onApply(unpack(s.params)),
    })))
  }
  // Append delayed results so they never displace a keyboard-highlighted command.
  if (query && response?.query === query) {
    for (const file of response.items) choices.push({
      group: '档案快览', label: file.name, icon: FileText, detail: file.mount_name + ' / ' + file.rel_path,
      run: () => onNavigate({ type: 'all' }, query, file.id),
    })
  }
  const active = Math.min(index, choices.length - 1)
  function run(choice: Choice) {
    onExecute()
    choice.run()
  }
  useEffect(() => {
    list.current?.querySelector('[aria-selected=true]')?.scrollIntoView({ block: 'nearest' })
  }, [active, query])
  return <Dialog kind="commands" label="命令面板" onClose={onClose} onKeyDown={e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (choices.length) setIndex((active + (e.key === 'ArrowDown' ? 1 : -1) + choices.length) % choices.length)
    } else if (e.key === 'Enter' && e.target instanceof HTMLInputElement) {
      e.preventDefault()
      if (choices[active]) run(choices[active])
      else if (loading) enterPending.current = true
    }
  }}>
    <header className="fx-header">
      {loading ? <Loader2 size={19} className="animate-spin" /> : <Search size={19} />}
      <input data-initial="" role="combobox" aria-label="搜索命令或档案" placeholder="输入命令、目录、标签或文件名…"
        aria-expanded="true" aria-controls="command-list" autoComplete="off" maxLength={1024}
        aria-activedescendant={active < 0 ? undefined : 'command-' + active}
        value={input} onChange={e => {
          enterPending.current = false
          setInput(e.target.value)
          setIndex(0)
          list.current?.scrollTo(0, 0)
        }} />
      <button className="fx-btn fx-icon" aria-label="关闭命令面板" onClick={onClose}><X size={17} /></button>
    </header>
    <div className="fx-scroll" ref={list} id="command-list" role="listbox" aria-label="可执行命令与档案">
      {choices.map(({ group, label, icon: Icon, detail }, i) => <div key={group + i} role="presentation">
        {choices[i - 1]?.group !== group && <h3>{group}</h3>}
        <button role="option" id={'command-' + i} aria-selected={active === i} tabIndex={-1}
          onPointerMove={() => setIndex(i)} onClick={() => run(choices[i])}>
          <Icon size={17} /><span><b>{label}</b>{detail && <small>{detail}</small>}</span>
          {active === i && <CornerDownLeft size={15} />}
        </button>
      </div>)}
      {query && response?.query === query && response.failed
        ? <p role="alert">档案搜索暂不可用，请稍后重试</p>
        : !choices.length && <p role="status">{loading ? '正在搜索本地索引…' : '未找到匹配项，试试文件名或其他关键词'}</p>}
    </div>
    <footer className="fx-footer fx-sub"><span>↑ ↓ 选择　 Enter 执行</span><span>Esc 关闭</span></footer>
  </Dialog>
}
