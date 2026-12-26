import { useEffect, useId, useRef, useState } from 'react'
import { Check, Copy, ExternalLink, Eye, FolderOpen, Plus, Sparkles, X } from 'lucide-react'
import { api } from '../api'
import type { EntryItem, TagItem } from '../types'
import { CATEGORY_STYLE, formatBytes, formatDateTime } from '../utils'
import { Dialog } from './Dialog'
import { FileMark, FilePreview, StarButton } from './FilePreview'

interface DetailDrawerProps {
  onAnalyze: () => void
  entry: EntryItem
  allTags: TagItem[]
  covered?: boolean
  onClose: () => void
  onEntryUpdated: (updated: EntryItem) => void
  onToggleStar: (entry: EntryItem) => void
  onOpen: (entry: EntryItem) => void
  onReveal: (entry: EntryItem) => void
  onQuickLook: (entry: EntryItem) => void
  onNotify: (msg: string) => void
}

const TAG_PALETTE = [
  ['陶红', '#C5522D'], ['松绿', '#2D7554'], ['深蓝', '#2B6294'],
  ['琥珀', '#B27816'], ['紫藤', '#784B88'], ['岩灰', '#5A564D'],
]
const NARROW = '(max-width: 1080px)'

export function DetailDrawer({
  onAnalyze,
  entry, allTags, covered, onClose, onEntryUpdated, onToggleStar, onOpen, onReveal, onQuickLook, onNotify,
}: DetailDrawerProps) {
  const title = useId()
  const editor = useId()
  const [narrow, setNarrow] = useState(() => window.matchMedia?.(NARROW).matches ?? false)
  const [draft, setDraft] = useState<string | null>(null)
  const note = draft ?? entry.note ?? ''
  const dirty = note !== (entry.note || '')
  const [savingTags, setSavingTags] = useState(false)
  const [savingNote, setSavingNote] = useState(false)
  const [noteError, setNoteError] = useState('')
  const [tagError, setTagError] = useState('')
  const [saved, setSaved] = useState(false)
  const [copied, setCopied] = useState(false)
  const [newTagName, setNewTagName] = useState('')
  const [newTagColor, setNewTagColor] = useState(TAG_PALETTE[0][1])
  const inFlight = useRef<Promise<boolean> | null>(null)
  const live = useRef(false)
  const copyTimer = useRef<number | undefined>(undefined)
  const style = CATEGORY_STYLE[entry.category] || CATEGORY_STYLE.other
  const assignedTagIds = new Set(entry.tags.map(tag => tag.id))

  useEffect(() => {
    live.current = true
    const query = window.matchMedia?.(NARROW)
    const change = () => setNarrow(query.matches)
    query?.addEventListener?.('change', change)
    return () => {
      live.current = false
      clearTimeout(copyTimer.current)
      query?.removeEventListener?.('change', change)
    }
  }, [])

  const copyPath = async () => {
    try {
      await navigator.clipboard.writeText(entry.path)
      if (!live.current) return
      setCopied(true)
      onNotify('已复制原文件完整路径')
      clearTimeout(copyTimer.current)
      copyTimer.current = window.setTimeout(() => setCopied(false), 1600)
    } catch {
      onNotify('复制失败，可直接选中路径复制')
    }
  }

  // Blur, Ctrl+Enter and dismissal can race. Wait for the same update and keep a failed draft.
  const saveNote = () => {
    if (inFlight.current) return inFlight.current
    if (!dirty) return Promise.resolve(true)
    setSavingNote(true)
    setNoteError('')
    inFlight.current = api.updateEntry(entry.id, { note }).then(updated => {
      onEntryUpdated(updated)
      setDraft(current => current === note ? null : current)
      setSaved(true)
      onNotify('「' + entry.name + '」备注已保存')
      return true
    }).catch(err => {
      const reason = err instanceof Error ? err.message : '请重试'
      setNoteError(reason)
      onNotify('「' + entry.name + '」备注保存失败：' + reason)
      return false
    }).finally(() => {
      inFlight.current = null
      setSavingNote(false)
    })
    return inFlight.current
  }
  const close = () => {
    if (!dirty && !inFlight.current) onClose()
    else void saveNote().then(ok => { if (ok && live.current) onClose() })
  }

  const saveTags = async (tagId: number | null) => {
    const name = newTagName.trim()
    if (savingTags || (tagId === null && !name)) return
    setTagError('')
    setSavingTags(true)
    try {
      const next = new Set(assignedTagIds)
      if (tagId !== null) {
        if (next.has(tagId)) next.delete(tagId)
        else next.add(tagId)
      } else {
        const tag = allTags.find(item => item.name === name) ?? await api.createTag(name, newTagColor)
        next.add(tag.id)
      }
      onEntryUpdated(await api.setEntryTags(entry.id, Array.from(next)))
      if (tagId === null) {
        setNewTagName('')
        onNotify('已添加标签「' + name + '」')
      }
    } catch (err) {
      const reason = err instanceof Error ? err.message : '标签保存失败'
      setTagError(reason)
      onNotify(reason)
    } finally {
      setSavingTags(false)
    }
  }

  if (narrow && covered) return null
  const content = (
    <aside className="fx-inspector" aria-labelledby={title} onKeyDown={event => {
      if (!narrow && event.key === 'Escape' && !event.nativeEvent.isComposing) {
        event.stopPropagation()
        event.preventDefault()
        close()
      }
    }}>
      <header className="fx-header">
        <div className="flex min-w-0 items-center gap-2.5">
          <FileMark entry={entry} />
          <div className="min-w-0">
            <p className="fx-sub truncate">{style.label}</p>
            <h2 id={title} title={entry.name} className="truncate">{entry.name}</h2>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <StarButton entry={entry} onToggle={onToggleStar} />
          <button type="button" className="fx-btn fx-icon" aria-label="关闭详情" title="关闭详情 (Esc)" onClick={close}>
            <X size={18} />
          </button>
        </div>
      </header>

      <div className="fx-scroll space-y-5 px-[18px] py-4">
        {entry.search_hit && <section className="p-3 rounded-xl bg-[var(--forest-soft)]">
          <h3 className="text-xs font-semibold text-[var(--forest)]">{entry.search_hit.scope}匹配</h3>
          <p className="mt-1.5 leading-6 whitespace-pre-wrap">{entry.search_hit.before}<mark
            className="bg-[var(--accent-soft)] text-[var(--accent)] font-semibold">{entry.search_hit.match}</mark>{entry.search_hit.after}</p>
        </section>}
        <section aria-label="预览与操作">
          <div className="mb-3 flex flex-col overflow-hidden rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)]">
            <FilePreview entry={entry} compact onOpen={onOpen} />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <button type="button" className="fx-btn fx-main" title="使用系统默认程序打开" onClick={() => onOpen(entry)}>
              <ExternalLink size={15} />打开
            </button>
            <button type="button" className="fx-btn fx-outline" title="大屏预览 (Space)" onClick={() => onQuickLook(entry)}>
              <Eye size={15} />预览
            </button>
            <button type="button" className="fx-btn fx-outline" title="在资源管理器中定位" onClick={() => onReveal(entry)}>
              <FolderOpen size={15} />定位
            </button>
          </div>
        </section>

        <section className="space-y-2.5">
          <h3 className="fx-label">原文件信息</h3>
          <dl className="grid grid-cols-[auto_1fr] items-baseline gap-x-4 gap-y-2 text-[12.5px]">
            {[
              ['所属挂载', entry.mount_name], ['大小', formatBytes(entry.size)], ['修改时间', formatDateTime(entry.mtime)],
            ].map(([name, value]) => (
              <div className="contents" key={name}>
                <dt className="fx-sub">{name}</dt><dd className="text-right">{value}</dd>
              </div>
            ))}
            <div className="col-span-2 flex items-start gap-2 rounded-[10px] bg-[var(--bg-canvas)] p-2.5">
              <dt className="sr-only">完整路径</dt>
              <dd className="fx-location min-w-0 flex-1 select-all self-center text-[12px]">{entry.path}</dd>
              <dd>
                <button type="button" className="fx-btn fx-icon fx-outline" onClick={copyPath}
                  title="复制路径" aria-label={copied ? '路径已复制' : '复制路径'}>
                  {copied ? <Check size={15} className="text-[var(--forest)]" /> : <Copy size={15} />}
                </button>
              </dd>
            </div>
          </dl>
        </section>

        <section className="space-y-2 border-t border-[var(--border-subtle)] pt-4">
          <div className="flex items-center justify-between">
            <h3 className="fx-label flex items-center gap-1.5"><Sparkles size={15} />智能摘要</h3>
            <button className="fx-btn fx-outline" onClick={onAnalyze}>{entry.ai_summary ? '智能整理' : '生成摘要与标签'}</button>
          </div>
          {entry.ai_summary && <p className="text-[13px] leading-6 text-[var(--ink-secondary)]">{entry.ai_summary}</p>}
        </section>
        <section className="space-y-3 border-t border-[var(--border-subtle)] pt-4" aria-busy={savingTags}>
          <div className="flex items-center justify-between">
            <h3 className="fx-label">标签</h3>
            <span className="fx-sub" role="status">{savingTags ? '保存中…' : '已选 ' + assignedTagIds.size + ' 个'}</span>
          </div>
          {!!allTags.length && <div className="flex flex-wrap gap-1.5">
            {allTags.map(tag => {
              const active = assignedTagIds.has(tag.id)
              return (
                <button key={tag.id} type="button" className="fx-btn fx-outline max-w-full" aria-pressed={active}
                  disabled={savingTags} onClick={() => saveTags(tag.id)}>
                  <span className="size-2 shrink-0 rounded-full" style={{ backgroundColor: tag.color }} />
                  <span className="truncate" title={tag.name}>{tag.name}</span>{active && <Check size={13} />}
                </button>
              )
            })}
          </div>}
          <form className="space-y-2" onSubmit={e => { e.preventDefault(); void saveTags(null) }}>
            <div className="flex gap-2">
              <input type="text" value={newTagName} maxLength={40} aria-label="新标签名称" placeholder="新建标签"
                className="fx-field flex-1" disabled={savingTags}
                onChange={e => setNewTagName(e.target.value)} />
              <button type="submit" className="fx-btn fx-outline" disabled={!newTagName.trim() || savingTags}>
                <Plus size={14} />添加
              </button>
            </div>
            <div role="group" aria-label="标签颜色" className="flex flex-wrap gap-1">
              {TAG_PALETTE.map(([name, color]) => (
                <button key={color} type="button" disabled={savingTags} aria-label={name} title={name}
                  aria-pressed={newTagColor === color} onClick={() => setNewTagColor(color)}
                  className="grid size-7 cursor-pointer place-items-center rounded-full hover:bg-[var(--bg-hover)]">
                  <span className="grid size-[18px] place-items-center rounded-full" style={{ backgroundColor: color }}>
                    {newTagColor === color && <Check size={12} color="#fff" strokeWidth={3} />}
                  </span>
                </button>
              ))}
            </div>
          </form>
          {tagError && <p role="alert" className="fx-error">{tagError}</p>}
        </section>

        <section className="space-y-2.5 border-t border-[var(--border-subtle)] pt-4">
          <div className="flex items-center justify-between">
            <label className="fx-label" htmlFor={editor}>备注</label>
            <span role="status" className="fx-sub">
              {savingNote ? '保存中…' : dirty ? '未保存' : saved ? '已保存' : '仅保存在拾序'}
            </span>
          </div>
          <textarea id={editor} rows={3} value={note} className="fx-field block w-full resize-y"
            placeholder="记录来源、用途或检索线索…" readOnly={savingNote}
            onChange={event => { setDraft(event.target.value); setNoteError(''); setSaved(false) }}
            onKeyDown={event => {
              if (event.nativeEvent.isComposing) return
              if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
                event.preventDefault()
                void saveNote()
              }
            }}
            onBlur={() => void saveNote()} />
          {noteError ? (
            <div role="alert" className="fx-error">
              <p>保存失败：{noteError}</p>
              <div className="mt-2 flex gap-2">
                <button type="button" className="fx-btn fx-outline" onClick={() => void saveNote()}>重试保存</button>
                <button type="button" className="fx-btn" onClick={() => { setDraft(null); setNoteError('') }}>放弃修改</button>
              </div>
            </div>
          ) : <p className="fx-sub">移开焦点或按 Ctrl + Enter 保存，不修改原文件。</p>}
        </section>
      </div>
    </aside>
  )

  return narrow ? (
    <Dialog kind="detail" label={'详情：' + entry.name} returnEntryId={entry.id} onClose={close}>{content}</Dialog>
  ) : content
}
