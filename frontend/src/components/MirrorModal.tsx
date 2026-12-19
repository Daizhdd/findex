import { useId, useLayoutEffect, useRef, useState } from 'react'
import { ArrowLeft, Check, CheckCircle2, Eye, FolderOpen, FolderOutput, Link2, PanelsTopLeft, X } from 'lucide-react'
import { api } from '../api'
import type { NavSection } from '../types'
import { Dialog } from './Dialog'
import { FolderPickerModal } from './FolderPickerModal'

interface MirrorModalProps {
  activeNav: NavSection
  search: string
  scopeLabel: string
  selectedEntryIds?: number[]
  onClose: () => void
  onExported: () => void
}

type MirrorResult = Awaited<ReturnType<typeof api.exportMirror>>
const layouts = { category: '按分类', tag: '按标签', flat: '不分组' }
const modes = {
  shortcut: { title: '快捷方式', caption: '推荐，支持跨盘与工程目录。', icon: PanelsTopLeft },
  hardlink: { title: '同盘硬链接', caption: '跨盘或工程改用快捷方式。', icon: Link2 },
}

export function MirrorModal({
  activeNav,
  search,
  scopeLabel,
  selectedEntryIds,
  onClose,
  onExported,
}: MirrorModalProps) {
  const isBatchSelection = Boolean(selectedEntryIds && selectedEntryIds.length > 0)
  const effectiveScopeLabel = isBatchSelection ? `已选 ${selectedEntryIds!.length} 项档案` : scopeLabel
  const field = useId()
  const [targetDir, setTargetDir] = useState('')
  const [mode, setMode] = useState<keyof typeof modes>('shortcut')
  const [groupBy, setGroupBy] = useState<keyof typeof layouts>('category')
  const [cleanPrevious, setCleanPrevious] = useState(true)
  const [showFolderPicker, setShowFolderPicker] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState('')
  const [response, setResponse] = useState<{ key: string; data: MirrorResult } | null>(null)
  const busy = useRef(false)
  const summary = useRef<HTMLDivElement>(null)
  const folder = useRef<HTMLInputElement>(null)

  const request = {
    target_dir: targetDir.trim(),
    mode,
    group_by: groupBy,
    q: isBatchSelection ? '' : search.trim(),
    collection_id: isBatchSelection ? null : activeNav.type === 'collection' ? activeNav.collectionId : null,
    category: isBatchSelection ? null : activeNav.type === 'category' ? activeNav.category : null,
    mount_id: isBatchSelection ? null : activeNav.type === 'mount' ? activeNav.mountId : null,
    tag_id: isBatchSelection ? null : activeNav.type === 'tag' ? activeNav.tagId : null,
    starred: isBatchSelection ? null : activeNav.type === 'starred' ? true : null,
    entry_ids: isBatchSelection ? selectedEntryIds : null,
    clean_previous: cleanPrevious,
  }
  const key = JSON.stringify(request)
  const result = response?.key === key ? response.data : null
  const confirming = result?.preview === true
  const complete = result?.preview === false

  useLayoutEffect(() => {
    if (response && response.key !== key) setResponse(null)
  }, [key, response])

  useLayoutEffect(() => {
    if (result) summary.current?.focus()
    else if (!exporting) folder.current?.focus()
  }, [result, exporting])

  // The settings form can only preview. A separate explicit button submits the reviewed plan.
  const run = async (confirm: boolean) => {
    if (busy.current || complete || confirm !== confirming) return
    if (!request.target_dir) {
      setError('请先选择或输入镜像输出目录。')
      folder.current?.focus()
      return
    }
    busy.current = true
    setExporting(true)
    setError('')
    try {
      const data = await api.exportMirror({
        ...request, preview: !confirm, preview_token: confirm ? result?.preview_token : undefined,
      })
      if (!confirm && (!data.preview || !data.preview_token)) {
        throw new Error('未收到有效的预览凭据，请重试。')
      }
      setResponse({ key, data })
      if (confirm && !data.preview) onExported()
    } catch (err) {
      setResponse(null)
      setError(err instanceof Error ? err.message : '镜像导出失败，请重新预览。')
    } finally {
      busy.current = false
      setExporting(false)
    }
  }

  return (
    <>
      <Dialog kind="mirror" label="导出镜像" locked={exporting} onClose={onClose}>
        <header className="fx-header">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="grid size-9 shrink-0 place-items-center rounded-[10px] bg-[var(--accent-soft)] text-[var(--accent)]">
              <FolderOutput size={18} />
            </span>
            <h2>导出镜像</h2>
            {!complete && <span className="fx-sub">{confirming ? '2 / 2  核对预览' : '1 / 2  设置'}</span>}
          </div>
          <button type="button" className="fx-btn fx-icon" onClick={onClose} aria-label="关闭镜像导出" disabled={exporting}>
            <X size={18} />
          </button>
        </header>

        {!result ? (
          <form className="flex min-h-0 flex-1 flex-col" onSubmit={e => { e.preventDefault(); void run(false) }}>
            <div className="fx-scroll">
              <fieldset disabled={exporting} className="min-w-0 space-y-4 px-5 py-4">
                <div className="rounded-xl bg-[var(--bg-canvas)] px-3.5 py-3">
                  <p className="font-medium">{effectiveScopeLabel}{request.q && ' · 搜索「' + request.q + '」'}</p>
                  <p className="fx-sub mt-1">
                    {isBatchSelection
                      ? '仅导出当前多选的条目，不影响未选中文件。'
                      : '包含所有匹配项，不限当前页。单次最多 5,000 项。'}
                  </p>
                </div>

                <div className="space-y-1.5">
                  <label className="fx-label" htmlFor={field}>镜像输出目录</label>
                  <div className="flex items-stretch gap-2">
                    <input type="text" ref={folder} id={field} data-initial value={targetDir}
                      onChange={e => { setTargetDir(e.target.value); setError('') }}
                      placeholder="例如 D:\Findex_Mirror" className="fx-field fx-location flex-1"
                      aria-describedby={field + '-hint'} />
                    <button type="button" className="fx-btn fx-outline" onClick={() => setShowFolderPicker(true)}>
                      <FolderOpen size={15} />浏览
                    </button>
                  </div>
                  <p className="fx-sub" id={field + '-hint'}>请选择独立目录，与挂载目录不能互相包含。</p>
                </div>

                <fieldset className="min-w-0 space-y-2">
                  <legend className="fx-label">链接方式</legend>
                  <div className="grid grid-cols-2 gap-2">
                    {(Object.keys(modes) as (keyof typeof modes)[]).map(value => {
                      const { title, caption, icon: Icon } = modes[value]
                      const active = mode === value
                      return (
                        <button key={value} type="button" onClick={() => setMode(value)} aria-pressed={active}
                          className={'min-w-0 cursor-pointer rounded-xl border p-3 text-left transition-colors ' +
                            (active ? 'border-[var(--accent)] bg-[var(--accent-soft)]' :
                              'border-[var(--border-subtle)] hover:border-[var(--border-strong)]')}>
                          <span className="flex items-center gap-1.5 font-medium">
                            <Icon className="hidden shrink-0 sm:inline" size={15} />{title}
                            {active && <Check className="ml-auto shrink-0 text-[var(--accent)]" size={15} />}
                          </span>
                          <span className="fx-sub mt-1 block">{caption}</span>
                        </button>
                      )
                    })}
                  </div>
                  {mode === 'hardlink' ? <p role="alert" className="fx-error">硬链接不是备份。直接改写镜像中的文件会同时更改原件。</p>
                    : <p className="fx-sub">通过快捷方式打开后，编辑的仍是原文件。</p>}
                </fieldset>

                <fieldset className="min-w-0 space-y-2">
                  <legend className="fx-label">目录组织方式</legend>
                  <div className="fx-options">
                    {(Object.keys(layouts) as (keyof typeof layouts)[]).map(value => (
                      <button key={value} type="button" aria-pressed={groupBy === value}
                        className="fx-btn flex-1" onClick={() => setGroupBy(value)}>{layouts[value]}</button>
                    ))}
                  </div>
                  {groupBy === 'tag' && <p className="fx-sub">一项有多个标签时，会在每个标签目录各生成一个链接。</p>}
                </fieldset>

                <label className="flex cursor-pointer items-start gap-2">
                  <input type="checkbox" checked={cleanPrevious} onChange={e => setCleanPrevious(e.target.checked)}
                    className="mt-0.5 size-4 shrink-0 accent-[var(--accent)]" />
                  <span>替换输出目录中可核实的旧链接
                    <span className="fx-sub block">包括本次筛选范围以外的链接，下一步可核对数量。</span>
                  </span>
                </label>
              </fieldset>
            </div>
            {error && <div className="fx-error mx-4 mb-3 max-h-[25dvh] overflow-auto" role="alert">{error}</div>}
            <footer className="fx-footer">
              <button type="button" disabled={exporting} className="fx-btn" onClick={onClose}>取消</button>
              <button type="submit" disabled={exporting} className="fx-btn fx-main" aria-live="polite">
                <Eye size={15} />{exporting ? '正在预览…' : '预览导出'}
              </button>
            </footer>
          </form>
        ) : (
          <>
            <div className="fx-scroll space-y-4 px-5 py-5" tabIndex={-1} ref={summary} role="status">
              <div className="flex items-center gap-2 text-[16px] font-semibold">
                {confirming ? <Eye size={19} className="text-[var(--accent)]" /> :
                  <CheckCircle2 size={19} className="text-[var(--forest)]" />}
                {confirming ? '预览已就绪，尚未写入' : '导出完成'}
              </div>
              <dl className="grid grid-cols-3 gap-1 rounded-xl bg-[var(--bg-canvas)] px-2 py-4 text-center">
                {[
                  ['匹配项', result.matched],
                  [confirming ? '将生成链接' : '生成链接', confirming ? result.planned : result.total_exported],
                  [confirming ? '将清理旧链接' : '清理旧链接', confirming ? result.to_clean : result.cleaned_previous],
                ].map(([name, value]) => (
                  <div className="flex flex-col-reverse gap-1" key={name}>
                    <dt className="fx-sub">{name}</dt><dd className="text-[22px] leading-none font-semibold">{value}</dd>
                  </div>
                ))}
              </dl>
              <div className="space-y-1">
                <h3 className="fx-label">{effectiveScopeLabel}{request.q && ' · 搜索「' + request.q + '」'}</h3>
                <p className="fx-sub">{layouts[groupBy]} · {confirming ? modes[mode].title :
                  '硬链接 ' + result.hardlinks_created + ' 个 · 快捷方式 ' + result.shortcuts_created + ' 个'} · 跳过 {result.skipped} 项</p>
                {result.preserved > 0 && <p className="fx-sub">保留 {result.preserved} 个已变动的文件。</p>}
              </div>
              <div>
                <h3 className="fx-label">镜像输出目录</h3>
                <p className="fx-location fx-sub mt-1 select-all">{result.target_dir}</p>
              </div>
              {confirming && result.to_clean > 0 && <p role="alert" className="fx-error">
                将替换 {result.to_clean} 个旧链接，其中可能包含筛选范围外的链接。
              </p>}
              {mode === 'hardlink' && <p className="fx-sub">硬链接不是备份，改写文件也会更改原件。</p>}
            </div>

            <footer className="fx-footer">
              {complete ? (
                <button type="button" className="fx-btn fx-main ml-auto" onClick={onClose}>完成</button>
              ) : (
                <>
                  <button type="button" disabled={exporting} className="fx-btn" onClick={() => setResponse(null)}>
                    <ArrowLeft size={15} />修改设置
                  </button>
                  <button type="button" disabled={exporting} className="fx-btn fx-main" aria-live="polite"
                    onClick={event => { if (event.detail <= 1) void run(true) }}>
                    <FolderOutput size={15} />{exporting ? '正在导出…' : '确认导出'}
                  </button>
                </>
              )}
            </footer>
          </>
        )}
      </Dialog>

      {showFolderPicker && <FolderPickerModal
        title="选择镜像输出文件夹" initialPath={targetDir}
        onSelect={chosen => { setTargetDir(chosen); setError('') }}
        onClose={() => setShowFolderPicker(false)}
      />}
    </>
  )
}
