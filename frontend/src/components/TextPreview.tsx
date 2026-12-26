import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Check, ChevronDown, ChevronUp, Copy, Search, Table2, WrapText, X } from 'lucide-react'
import type { EntryPreview } from '../types'
import './textPreview.css'

type Hit = { start: number; end: number; row?: number; col?: number }
type Table = NonNullable<EntryPreview['table']>
function find(text: string, table: Table | undefined, term: string) {
  if (!term) return []
  const re = new RegExp(term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'giu')
  const hits: Hit[] = []
  function scan(s: string, row?: number, col?: number) {
    for (const m of s.matchAll(re)) {
      hits.push({ start: m.index!, end: m.index! + m[0].length, row, col })
    }
  }
  if (table) table.rows.forEach((r, i) => r.forEach((s, j) => scan(s, i, j)))
  else scan(text)
  return hits
}
function column(i: number) {
  return (i >= 26 ? 'A' : '') + String.fromCharCode(65 + (i % 26))
}
function highlight(value: string, hit?: Hit) {
  if (!hit) return value
  return (
    <>
      {value.slice(0, hit.start)}
      <mark>{value.slice(hit.start, hit.end)}</mark>
      {value.slice(hit.end)}
    </>
  )
}
function Delimited({ data, hit }: { data: Table; hit?: Hit }) {
  const count = Math.max(...data.rows.map((r) => r.length))
  const cols = Array.from({ length: count }, (_, i) => i)
  return (
    <table className="tx-grid" aria-label="表格内容">
      <thead>
        <tr>
          <th scope="col">#</th>
          {cols.map((i) => (
            <th scope="col" key={i} data-current={i === hit?.col}>
              {column(i)}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {data.rows.map((r, i) => (
          <tr key={i}>
            <th scope="row" data-current={i === hit?.row}>
              {i + 1}
            </th>
            {cols.map((j) => (
              <td key={j} data-current={i === hit?.row && j === hit.col}>
                {highlight(r[j] ?? '', i === hit?.row && j === hit.col ? hit : undefined)}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
export function TextPreview({ preview, initialQuery }: { preview: EntryPreview; initialQuery: string }) {
  const text = preview.content ?? ''
  const [grid, setGrid] = useState(
    () => !!preview.table && (!initialQuery || !!find(text, preview.table, initialQuery).length),
  )
  const data = grid ? preview.table : undefined
  const [wrap, setWrap] = useState(true)
  const [term, setTerm] = useState(initialQuery)
  const [index, setIndex] = useState(0)
  const [copyLabel, setCopyLabel] = useState('')
  const field = useRef<HTMLInputElement>(null)
  const section = useRef<HTMLDivElement>(null)
  const hits = useMemo(() => find(text, data, term), [text, data, term])
  const hit = hits[index]
  const location =
    hit &&
    (hit.row !== undefined && hit.col !== undefined
      ? column(hit.col) + (hit.row + 1)
      : '第 ' + text.slice(0, hit.start).split(/\r\n?|\n/).length + ' 行')
  function step(dir: number) {
    if (hits.length) setIndex((i) => (i + dir + hits.length) % hits.length)
  }
  function clear() {
    setTerm('')
    setIndex(0)
    field.current?.focus()
  }
  function switchMode(useTable: boolean) {
    setGrid(useTable)
    setIndex(0)
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setCopyLabel('已复制')
    } catch {
      setCopyLabel('复制失败')
    }
  }
  useEffect(() => {
    if (!copyLabel) return
    const timer = setTimeout(() => setCopyLabel(''), 2000)
    return () => clearTimeout(timer)
  }, [copyLabel])
  useLayoutEffect(() => {
    if (hit) section.current?.querySelector('mark')?.scrollIntoView({ block: 'center', inline: 'center' })
    else section.current?.scrollTo(0, 0)
  }, [hit, grid, wrap])
  return (
    <>
      <div className="fx-toolbar">
        {preview.table && (
          <div className="fx-options" role="group" aria-label="表格显示方式">
            <button className="fx-btn" onClick={() => switchMode(true)} aria-pressed={grid}>
              <Table2 size={15} />
              表格
            </button>
            <button className="fx-btn" onClick={() => switchMode(false)} aria-pressed={!grid}>
              原文
            </button>
          </div>
        )}
        <span className="fx-sub">
          {preview.encoding ?? 'UTF-8'}
          {preview.truncated ? ' · 前 64 KiB' : ''}
        </span>
        {data && (
          <span className="fx-sub">
            {data.rows.length} 行 · {Math.max(...data.rows.map((r) => r.length))} 列
          </span>
        )}
        <div className="ml-auto flex items-center">
          {!grid && (
            <button
              aria-label="自动换行"
              title="自动换行"
              className="fx-btn"
              aria-pressed={wrap}
              onClick={() => setWrap(!wrap)}
            >
              <WrapText size={15} />
              <span className="hidden sm:inline">自动换行</span>
            </button>
          )}
          <button
            className="fx-btn"
            disabled={!text}
            onClick={copy}
            aria-label="复制预览原文"
            title="复制预览原文"
          >
            {copyLabel === '已复制' ? <Check size={15} /> : <Copy size={15} />}
            <span className={copyLabel ? '' : 'hidden sm:inline'}>{copyLabel || '复制原文'}</span>
          </button>
        </div>
        <div
          className="tx-find"
          role="search"
          aria-label="文本内查找"
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing) return
            if (e.key === 'Enter' && e.target === field.current) {
              e.preventDefault()
              step(e.shiftKey ? -1 : 1)
            }
            if (e.key === 'Escape' && term) {
              e.preventDefault()
              clear()
            }
          }}
        >
          <div className="tx-input">
            <Search size={15} />
            <input
              data-text-search
              ref={field}
              aria-label="查找预览文字"
              autoComplete="off"
              maxLength={512}
              placeholder="查找预览文字 (Ctrl + F)"
              value={term}
              onChange={(e) => {
                setIndex(0)
                setTerm(e.target.value)
              }}
            />
            {!!term && (
              <button aria-label="清除查找" onClick={clear}>
                <X size={15} />
              </button>
            )}
          </div>
          <span role="status" className="fx-sub">
            {location && <b className="text-[var(--accent)] mr-2">{location}</b>}
            {term && (hit ? index + 1 + ' / ' + hits.length : '无匹配')}
          </span>
          <button
            className="fx-btn fx-icon"
            disabled={!hits.length}
            aria-label="上一个匹配"
            title="上一个匹配 (Shift + Enter)"
            onClick={() => step(-1)}
          >
            <ChevronUp size={16} />
          </button>
          <button
            className="fx-btn fx-icon"
            disabled={!hits.length}
            aria-label="下一个匹配"
            title="下一个匹配 (Enter)"
            onClick={() => step(1)}
          >
            <ChevronDown size={16} />
          </button>
        </div>
      </div>
      <div className="fx-scroll tx-sheet" role="region" tabIndex={0} aria-label="文件内容" ref={section}>
        {data ? (
          <Delimited data={data} hit={hit} />
        ) : text ? (
          <pre
            className={
              'm-0 font-mono-num leading-[1.8] [tab-size:4] text-[13.5px] ' +
              (wrap ? 'whitespace-pre-wrap [overflow-wrap:anywhere]' : 'whitespace-pre')
            }
          >
            {highlight(text, hit)}
          </pre>
        ) : (
          <p className="fx-sub">文件为空</p>
        )}
        {(data?.clipped || preview.truncated) && (
          <p className="fx-sub mt-3 border-t border-[var(--border-subtle)] pt-3">
            {data
              ? '此表仅展示部分完整记录，可切换原文查看预览范围内的其他内容。'
              : '仅显示前 64 KiB，使用默认程序打开可查看完整内容。'}
          </p>
        )}
      </div>
    </>
  )
}
