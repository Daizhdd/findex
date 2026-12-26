import { Check, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Copy, Search, X } from 'lucide-react'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { OfficePage } from '../types'
import { findOfficeText, type OfficeHit } from './officeSearch'

interface Props {
  initialQuery?: string
  pages: OfficePage[]
  ext: string
  compact?: boolean
  truncated?: boolean
}

function highlight(text: string, hit?: OfficeHit) {
  if (!hit) return text
  return <>{text.slice(0, hit.start)}<mark className="rounded-sm bg-amber-300 text-stone-950">{text.slice(hit.start, hit.end)}</mark>{text.slice(hit.end)}</>
}

function PreviewTable({ rows, sheet, hit }: { rows: string[][]; sheet: boolean; hit?: OfficeHit }) {
  const columns = Math.max(...rows.map(row => row.length))
  const indexes = Array.from({ length: columns }, (_, i) => i)
  const label = (selected: boolean) => 'whitespace-nowrap border border-[var(--border-subtle)] px-3 py-1.5 text-center ' +
    (selected ? 'bg-[color-mix(in_srgb,var(--accent)_12%,var(--bg-surface))] font-semibold text-[var(--accent)]' : 'bg-[var(--bg-canvas)] font-normal text-[var(--ink-secondary)]')
  return (
    <div className={sheet ? 'overflow-x-auto scroll-pl-20' : 'overflow-x-auto'}>
      <table className="min-w-full border-collapse text-left text-[12.5px] leading-5 tabular-nums">
        {sheet && <thead><tr>{indexes.map(i => (
          <th key={i} scope="col" className={label(i === hit?.column) + (i ? '' : ' sticky left-0')}>{i ? String.fromCharCode(64 + i) : '#'}</th>
        ))}</tr></thead>}
        <tbody>{rows.map((row, r) => (
          <tr key={r} className="hover:bg-[var(--bg-hover)]">
            {indexes.map(i => i === 0 && sheet ? <th key={i} scope="row" className={label(r === hit?.row) + ' sticky left-0'}>{row[i]}</th> :
              <td key={i} className="min-w-24 max-w-72 whitespace-pre-wrap border border-[var(--border-subtle)] px-3 py-2 align-top [overflow-wrap:anywhere]">
                {highlight(row[i] ?? '', hit?.row === r && hit.column === i ? hit : undefined)}
              </td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function CopyExcerpt({ page }: { page: OfficePage }) {
  const [status, setStatus] = useState('')
  useEffect(() => {
    if (!status) return
    const t = setTimeout(() => setStatus(''), 2000)
    return () => clearTimeout(t)
  }, [status])
  const copy = async () => {
    const value = page.blocks.map(block => 'text' in block ? block.text :
      block.rows.map(row => (block.kind === 'sheet' ? row.slice(1) : row).join('\t')).join('\n')).join('\n')
    try {
      await navigator.clipboard.writeText(value)
      setStatus('已复制')
    } catch {
      setStatus('复制失败')
    }
  }
  return <button className="fx-btn ml-auto shrink-0" type="button" onClick={copy} disabled={!page.blocks.length}
    title="复制当前页的预览文本" aria-label="复制当前页的预览文本">
    {status === '已复制' ? <Check size={14} /> : <Copy size={14} />}
    {status || <span className="hidden sm:inline">复制文本</span>}
  </button>
}

export function OfficePreview({ pages: source, ext, compact, truncated, initialQuery='' }: Props) {
  const [raw, setRaw] = useState(!!initialQuery && ext.toLowerCase()==='.xlsx')
  const formatted = useMemo(() => {
    if (!source.some(page => page.blocks.some(block => 'display' in block && block.display))) return null
    return source.map(page => ({
      ...page,
      blocks: page.blocks.map(block => {
        if (!('rows' in block) || !block.display) return block
        const display = block.display
        return { ...block, rows: block.rows.map((row, r) =>
          row.map((value, c) => display[`${r}:${c}`] ?? value)) }
      }),
    }))
  }, [source])
  // Search, copy and table rendering must agree on the selected representation.
  const pages = raw || !formatted ? source : formatted
  const [manualPage, setManualPage] = useState(0)
  const [finding, setFinding] = useState(!!initialQuery)
  const [query, setQuery] = useState(initialQuery)
  const [cursor, setCursor] = useState(0)
  const field = useRef<HTMLInputElement>(null)
  const toggle = useRef<HTMLButtonElement>(null)
  const section = useRef<HTMLElement>(null)
  const matches = useMemo(() => findOfficeText(pages, query), [pages, query])
  const active = matches[cursor]
  const index = active?.page ?? manualPage
  const step = (delta: number) => {
    if (matches.length) setCursor(n => (n + delta + matches.length) % matches.length)
  }
  const setIndex = (next: number) => {
    setManualPage(next)
    setQuery('')
    setCursor(0)
  }
  const closeFind = () => {
    setIndex(index)
    setFinding(false)
    toggle.current?.focus()
  }
  useEffect(() => {
    if (compact) return
    const find = (event: KeyboardEvent) => {
      if (event.isComposing || event.defaultPrevented || event.altKey || event.shiftKey) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'f') {
        event.preventDefault()
        setFinding(true)
        field.current?.select()
      }
    }
    window.addEventListener('keydown', find)
    return () => window.removeEventListener('keydown', find)
  }, [compact])
  useLayoutEffect(() => {
    if (finding) field.current?.focus()
  }, [finding])
  useLayoutEffect(() => {
    if (active) section.current?.querySelector('mark')?.scrollIntoView({ block: 'center', inline: 'center' })
  }, [active])
  const page = pages[index]
  const block = active && page.blocks[active.block]
  const address = block?.kind === 'sheet' && active.row !== undefined && active.column !== undefined
    ? String.fromCharCode(64 + active.column) + block.rows[active.row][0] : ''
  const sheet = ext.toLowerCase() === '.xlsx'
  const slide = ext.toLowerCase() === '.pptx'
  const note = !sheet ? '仅提取文本，不含图片与原版式'
    : raw || !formatted ? '显示原始值，公式仅显示已缓存结果'
      : '已转换常用日期和数字格式，公式仅显示已缓存结果'
  return (
    <>
      {!compact && <div className="fx-toolbar">
        {pages.length > 1 ? <>
          <button className="fx-btn fx-icon" type="button" aria-label="前一页" disabled={!index} onClick={() => setIndex(index - 1)}>
            <ChevronLeft size={16} />
          </button>
          <select className="min-w-0 max-w-[44%] truncate rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-1.5 text-[13px]"
            aria-label={sheet ? '切换工作表' : '切换幻灯片'} value={index} onChange={e => setIndex(Number(e.target.value))}>
            {pages.map((p, i) => <option key={i} value={i}>{p.title}</option>)}
          </select>
          <button className="fx-btn fx-icon" type="button" aria-label="后一页" disabled={index === pages.length - 1} onClick={() => setIndex(index + 1)}>
            <ChevronRight size={16} />
          </button>
          <span className="fx-sub shrink-0">{index + 1} / {pages.length}</span>
        </> : <span className="fx-sub truncate">{page.title}</span>}
        <div className="ml-auto flex shrink-0 gap-1">
          <button type="button" ref={toggle} className="fx-btn fx-icon" aria-label="查找预览文字" aria-expanded={finding}
            title="查找预览文字 (Ctrl+F)" onClick={() => finding ? closeFind() : setFinding(true)}>
            <Search size={15} />
          </button>
          <CopyExcerpt key={index} page={page} />
        </div>
        {formatted && <div className="flex w-full items-center gap-3">
          <div className="fx-options" role="group" aria-label="表格数值显示方式">
            <button type="button" className="fx-btn" aria-pressed={!raw}
              onClick={() => { setManualPage(index); setRaw(false); setCursor(0) }}>易读值</button>
            <button type="button" className="fx-btn" aria-pressed={raw}
              onClick={() => { setManualPage(index); setRaw(true); setCursor(0) }}>原始值</button>
          </div>
          <span className="fx-sub">查找和复制使用当前显示值</span>
        </div>}
        {finding && <div className="flex w-full items-center gap-1" role="search" aria-label="Office 预览内查找"
          onKeyDown={e => {
            if (e.nativeEvent.isComposing) return
            if (e.key === 'Escape') {
              e.preventDefault()
              closeFind()
            } else if (e.key === 'Enter' && e.target === field.current) {
              e.preventDefault()
              step(e.shiftKey ? -1 : 1)
            }
          }}>
          <input ref={field} type="text" autoComplete="off" maxLength={256}
            className="min-w-0 flex-1 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-2 py-1.5"
            value={query} onChange={e => { setQuery(e.target.value); setCursor(0) }}
            placeholder="查找全部预览文字" aria-label="查找全部预览文字" />
          <span role="status" className="fx-sub shrink-0 px-1">
            {address && <strong className="mr-2 text-[var(--accent)]">{address}</strong>}
            {query.trim() && (matches.length ? `${cursor + 1} / ${matches.length}` : '无匹配')}
          </span>
          <button type="button" className="fx-btn fx-icon" aria-label="上一个匹配" disabled={!matches.length} onClick={() => step(-1)}><ChevronUp size={15} /></button>
          <button type="button" className="fx-btn fx-icon" aria-label="下一个匹配" disabled={!matches.length} onClick={() => step(1)}><ChevronDown size={15} /></button>
          <button type="button" className="fx-btn fx-icon" aria-label="关闭查找" onClick={closeFind}><X size={15} /></button>
        </div>}
      </div>}
      <section ref={section} key={index} tabIndex={0} role="region" aria-label="Office 内容"
        className={compact ? 'max-h-52 overflow-auto p-3 text-[12px]' : 'fx-scroll p-3 sm:p-6'}>
        <p className="fx-sub mb-3 text-center">
          {compact ? page.title + (pages.length > 1 ? ' · 空格查看其他页' : '') : note}
          {truncated && <span className="text-[var(--amber)]"> · 已截取部分内容</span>}
        </p>
        <article className={compact ? 'space-y-2' :
          'mx-auto space-y-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[14px] leading-[1.9] shadow-sm ' +
          (sheet ? 'p-2' : slide ? 'max-w-4xl p-5 sm:p-10' : 'max-w-3xl p-5 sm:px-14 sm:py-10')}>
          {!page.blocks.length && <p className="fx-sub py-8 text-center">这一页没有可提取的文字</p>}
          {page.blocks.map((block, i) => {
            const hit = active?.block === i ? active : undefined
            if ('rows' in block) return <PreviewTable key={i} rows={block.rows} sheet={block.kind === 'sheet'} hit={hit} />
            if (block.kind === 'heading') return <h3 key={i} className={'font-semibold [overflow-wrap:anywhere] ' +
              (compact ? 'text-[14px]' : slide ? 'text-[24px] text-[var(--accent)]' : 'text-[18px]')}>{highlight(block.text, hit)}</h3>
            return <p key={i} className="whitespace-pre-wrap [overflow-wrap:anywhere]">{highlight(block.text, hit)}</p>
          })}
        </article>
      </section>
    </>
  )
}
