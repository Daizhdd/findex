import { useState } from 'react'
import {
  Code2, Eye, ExternalLink, File, Focus, Folder, Music, RefreshCw, ShieldCheck, Star, WrapText,
  ZoomIn, ZoomOut,
} from 'lucide-react'
import { ZipPreview } from './ZipPreview'
import { useEntryPreview } from '../useEntryPreview'
import type { EntryItem } from '../types'
import { CATEGORY_STYLE, formatBytes, PROJECT_TYPE_LABELS } from '../utils'
import { CategoryIcon } from './CategoryIcon'
import { OfficePreview } from './OfficePreview'

export function FileMark({ entry }: { entry: EntryItem }) {
  const style = CATEGORY_STYLE[entry.category] || CATEGORY_STYLE.other
  return (
    <span aria-hidden="true" className="grid size-9 shrink-0 place-items-center rounded-[10px]"
      style={{ backgroundColor: style.softVar, color: style.colorVar }}>
      <CategoryIcon category={entry.category} className="size-[19px]" />
    </span>
  )
}

export function StarButton({ entry, onToggle }: { entry: EntryItem; onToggle: (entry: EntryItem) => void }) {
  const [pending, setPending] = useState(false)
  return (
    <button type="button" className="fx-btn fx-icon fx-star" title={entry.starred ? '取消星标' : '加星标'}
      aria-label="星标" aria-pressed={entry.starred} disabled={pending}
      onClick={async () => {
        setPending(true)
        try { await onToggle(entry) } finally { setPending(false) }
      }}>
      <Star size={17} fill={entry.starred ? 'currentColor' : 'none'} />
    </button>
  )
}

type PreviewProps = { entry: EntryItem; compact?: boolean; onOpen: (entry: EntryItem) => void }

/** Key the content, not the dialog: page changes reset source mode, scrolling and stale media. */
export function FilePreview(props: PreviewProps) {
  const { entry } = props
  const [attempt, setAttempt] = useState(0)
  return <PreviewContent key={[entry.id, entry.mtime, entry.size, entry.quick_hash, attempt].join(':')}
    {...props} retry={() => setAttempt(n => n + 1)} />
}

function PreviewContent({ entry, compact, onOpen, retry }: PreviewProps & { retry: () => void }) {
  const preview = useEntryPreview(entry)
  const [failed, setFailed] = useState(false)
  const [render, setRender] = useState(false)
  const [wrap, setWrap] = useState(true)
  const [zoom, setZoom] = useState<number | null>(null)
  const [dimensions, setDimensions] = useState<[number, number]>()
  const [fitScale, setFitScale] = useState(100)
  const html = !compact && !entry.is_project && /\.html?$/i.test(entry.ext)
  const projectType = PROJECT_TYPE_LABELS[entry.project_type] || entry.project_type || '工程'
  const scale = zoom ?? fitScale
  const mediaError = () => setFailed(true)
  if (!preview) return (
    <div role="status" className="fx-sub m-auto flex h-36 items-center justify-center gap-2">
      <span aria-hidden className="size-3.5 rounded-full border-2 border-[var(--border-strong)] border-t-[var(--accent)] motion-safe:animate-spin" />
      正在加载预览…
    </div>
  )

  if (preview.kind === 'office' && preview.pages?.length) return (
    <OfficePreview pages={preview.pages} truncated={preview.truncated} compact={compact} ext={entry.ext} />
  )

  if (preview.kind === 'text') return (
    <>
      {!compact && (
        <div className="fx-toolbar">
          {html && (
            <div role="group" aria-label="HTML 显示方式" className="fx-options">
              <button type="button" aria-pressed={!render} className="fx-btn" onClick={() => setRender(false)}>
                <Code2 size={15} />源码
              </button>
              <button type="button" aria-pressed={render} className="fx-btn" onClick={() => setRender(true)}>
                <Eye size={15} />静态预览
              </button>
            </div>
          )}
          <span className="fx-sub">{render ? '脚本已禁用' : html ? '' : '文本预览'}{preview.truncated && ' 仅显示前 64 KiB'}</span>
          {!render && <button type="button" aria-pressed={wrap} aria-label="自动换行"
            onClick={() => setWrap(!wrap)} className="fx-btn ml-auto" title="自动换行">
            <WrapText size={15} /><span className="hidden sm:inline">自动换行</span>
          </button>}
        </div>
      )}
      {render && html ? (
        <iframe
          srcDoc={'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:; base-uri \'none\'; form-action \'none\'">' + (preview.content ?? '')}
          title={entry.name}
          referrerPolicy="no-referrer"
          sandbox=""
          className="w-full min-h-0 flex-1 border-0 bg-white"
        />
      ) : (
        <div tabIndex={0} role="region" aria-label="文件内容"
          className={compact ? 'max-h-48 overflow-auto p-3' : 'fx-scroll bg-[var(--bg-elevated)] p-4 sm:px-8 sm:py-6'}>
          {preview.content ? (
            <pre className={'m-0 font-mono-num leading-[1.8] [tab-size:4] ' +
              (compact ? 'text-[12px] ' : 'text-[13.5px] ') +
              (wrap ? 'whitespace-pre-wrap [overflow-wrap:anywhere]' : 'whitespace-pre')}>{preview.content}</pre>
          ) : <p className="fx-sub">文件为空</p>}
          {preview.truncated && <p className="fx-sub mt-3 border-t border-[var(--border-subtle)] pt-3">
            仅显示前 64 KiB，使用默认程序打开可查看完整内容。
          </p>}
        </div>
      )}
    </>
  )

  if (preview.kind === 'zip') return <ZipPreview preview={preview} compact={compact} />

  if (preview.kind === 'project') return (
    <div className={compact ? 'max-h-52 overflow-auto p-3' : 'fx-scroll w-full max-w-3xl self-center p-5 sm:p-8'}>
      <p className="mb-3 flex items-center gap-2 font-medium">
        <ShieldCheck className="shrink-0 text-[var(--forest)]" size={17} />
        {projectType} · {entry.project_file_count} 个文件
      </p>
      <p className="fx-sub mb-3">工程已整体保护，仅列出顶层目录和文件。</p>
      <ul className={compact ? '' : 'grid gap-1 sm:grid-cols-2'}>
        {preview.children?.map(child => (
          <li key={child.name} title={child.name}
            className="flex min-w-0 items-center gap-2 rounded-lg bg-[var(--bg-surface)] px-2 py-1.5">
            {child.is_dir ? <Folder className="shrink-0 text-[var(--amber)]" size={15} /> :
              <File size={15} className="shrink-0 text-[var(--ink-secondary)]" />}
            <span className="truncate">{child.name}</span>
          </li>
        ))}
      </ul>
      {!preview.children?.length && <p className="fx-sub py-2">没有可显示的顶层项目</p>}
    </div>
  )

  if (preview.url && !failed) {
    if (preview.kind === 'image') return compact ? (
      <img src={preview.url} alt={entry.name} onError={mediaError}
        className="mx-auto max-h-60 max-w-full object-contain" />
    ) : (
      <>
        <div className="fx-scroll flex p-3" tabIndex={0} role="region" aria-label="图片预览">
          <img src={preview.url} alt={entry.name} onError={mediaError}
            onLoad={({ currentTarget: img }) => {
              setDimensions([img.naturalWidth, img.naturalHeight])
              setFitScale(Math.max(1, Math.round(img.width / img.naturalWidth * 100)))
            }}
            onDoubleClick={() => setZoom(zoom ? null : 100)}
            className={zoom ? 'm-auto max-w-none shrink-0 cursor-zoom-out' : 'm-auto max-h-full max-w-full cursor-zoom-in object-contain'}
            style={zoom && dimensions ? { width: dimensions[0] * zoom / 100, height: 'auto' } : undefined} />
        </div>
        <div className="fx-toolbar justify-center" role="group" aria-label="图片缩放">
          <button type="button" className="fx-btn fx-icon" disabled={!dimensions || scale <= 10}
            aria-label="缩小" onClick={() => setZoom(Math.max(10, scale - 25))}><ZoomOut size={16} /></button>
          <button type="button" className="fx-btn w-16" disabled={!dimensions}
            onClick={() => setZoom(100)} title="显示原始大小">{zoom ? zoom + '%' : '适应'}</button>
          <button type="button" className="fx-btn fx-icon" disabled={!dimensions || scale >= 400}
            aria-label="放大" onClick={() => setZoom(Math.min(400, scale + 25))}><ZoomIn size={16} /></button>
          <button type="button" className="fx-btn fx-icon" aria-label="适应窗口" title="适应窗口"
            onClick={() => setZoom(null)}><Focus size={16} /></button>
          {dimensions && <span className="fx-sub">{dimensions.join(' × ')}</span>}
        </div>
      </>
    )
    if (preview.kind === 'video') return (
      <video controls autoPlay={!compact} src={preview.url} onError={mediaError} aria-label={entry.name}
        className={compact ? 'max-h-60 w-full bg-black' : 'min-h-0 w-full flex-1 bg-black'} />
    )
    if (preview.kind === 'audio') return (
      <div className="fx-scroll flex w-full items-center justify-center p-3">
        <div className="my-auto w-full max-w-sm text-center">
          {!compact && <>
            <Music className="mx-auto mb-3 text-[var(--amber)]" size={32} />
            <p className="truncate text-[16px] font-semibold">{entry.name}</p>
            <p className="fx-sub mt-1 mb-5">{formatBytes(entry.size)}</p>
          </>}
          <audio controls autoPlay={!compact} src={preview.url} onError={mediaError}
            aria-label={entry.name} className="h-10 w-full" />
        </div>
      </div>
    )
    if (preview.kind === 'pdf') return <iframe src={preview.url} title={entry.name}
      className={compact ? 'h-60 w-full border-0 bg-white' : 'min-h-0 w-full flex-1 border-0 bg-white'} />
  }

  return (
    <div className="fx-scroll grid place-items-center p-5">
      <div className="flex max-w-sm flex-col items-center gap-3 text-center">
        {!compact && <FileMark entry={entry} />}
        <p className="fx-sub" role="status">{failed ? '无法加载媒体，请检查文件是否可用。' : preview.reason || '此格式暂不支持预览'}</p>
        <div className="flex flex-wrap justify-center gap-2">
          <button type="button" className="fx-btn fx-outline" onClick={retry}><RefreshCw size={14} />重试</button>
          {!compact && <button type="button" className="fx-btn fx-main" onClick={() => onOpen(entry)}>
            <ExternalLink size={14} />使用默认程序打开
          </button>}
        </div>
      </div>
    </div>
  )
}
