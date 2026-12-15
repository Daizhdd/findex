import { useEffect, useRef, useState } from 'react'
import { ArrowUp, Check, ChevronRight, ExternalLink, Folder, HardDrive, Monitor, Search, X } from 'lucide-react'
import { api } from '../api'
import { Dialog } from './Dialog'

interface FolderPickerModalProps {
  title?: string
  initialPath?: string
  onSelect: (path: string) => void
  onClose: () => void
}

type Directory = Awaited<ReturnType<typeof api.browseDirs>>

export function FolderPickerModal({
  title = '选择本地文件夹', initialPath = '', onSelect, onClose,
}: FolderPickerModalProps) {
  const [listing, setListing] = useState<Directory>()
  const [highlighted, setHighlighted] = useState('')
  const [filter, setFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [nativePicking, setNativePicking] = useState(false)
  const [error, setError] = useState('')
  const sequence = useRef(0)
  const current = listing?.current ?? ''
  const query = filter.trim().toLowerCase()
  const dirs = listing?.dirs.filter(dir => dir.name.toLowerCase().includes(query)) ?? []
  const chosen = highlighted || current

  const loadPath = async (path: string, initial = false) => {
    const ticket = ++sequence.current
    setLoading(true)
    setError('')
    setFilter('')
    setHighlighted('')
    try {
      const result = await api.browseDirs(path).catch(err => {
        // An unfinished, typed-in path can be absent. Do not redirect ordinary failed navigation.
        if (initial && path) return api.browseDirs('')
        throw err
      })
      if (sequence.current === ticket) setListing(result)
    } catch (err) {
      if (sequence.current === ticket) setError(err instanceof Error ? err.message : '读取目录失败')
    } finally {
      if (sequence.current === ticket) setLoading(false)
    }
  }

  useEffect(() => {
    void loadPath(initialPath.trim(), true)
    return () => { sequence.current++ }
  }, [initialPath])

  const select = (path: string) => {
    if (!path) return
    onSelect(path)
    onClose()
  }
  const pickNative = async () => {
    setError('')
    setNativePicking(true)
    try {
      const result = await api.pickDirectory(title, chosen)
      if (!result.cancelled && result.path) select(result.path)
    } catch (err) {
      setError(err instanceof Error ? err.message : '调用系统原生窗口失败')
    } finally {
      setNativePicking(false)
    }
  }

  return (
    <Dialog kind="picker" label={title} locked={nativePicking} onClose={onClose}>
      <header className="fx-header">
        <div className="flex min-w-0 items-center gap-2">
          <Folder size={18} className="hidden shrink-0 text-[var(--accent)] sm:inline" />
          <h2 className="truncate">{title}</h2>
        </div>
        <div className="flex items-center gap-1">
          <button type="button" className="fx-btn fx-outline" onClick={pickNative}
            disabled={nativePicking || loading} title="使用 Windows 系统窗口">
            <ExternalLink size={14} />{nativePicking ? '等待系统窗口…' : '系统窗口'}
          </button>
          <button type="button" className="fx-btn fx-icon" aria-label="关闭目录选择" disabled={nativePicking} onClick={onClose}>
            <X size={18} />
          </button>
        </div>
      </header>

      <fieldset className="flex min-h-0 min-w-0 flex-1 flex-col" disabled={nativePicking}>
        <div className="fx-toolbar">
          <button type="button" className="fx-btn fx-icon fx-outline" onClick={() => loadPath(listing?.parent ?? '')}
            disabled={!current || loading} aria-label="返回上一级" title="返回上一级">
            <ArrowUp size={16} />
          </button>
          <nav className="flex min-w-0 flex-1 items-center gap-0.5 overflow-x-auto" aria-label="目录层级">
            <button type="button" className="fx-btn" onClick={() => loadPath('')}>
              <Monitor size={15} />此电脑
            </button>
            {listing?.breadcrumbs.map(crumb => (
              <div key={crumb.path} className="flex shrink-0 items-center gap-0.5">
                <ChevronRight size={13} className="text-[var(--ink-secondary)]" />
                <button type="button" className="fx-btn" onClick={() => loadPath(crumb.path)}
                  aria-current={crumb.path === current ? 'location' : undefined}>{crumb.name}</button>
              </div>
            ))}
          </nav>
          <label className="fx-field flex w-full items-center gap-1.5 py-1.5 sm:w-36">
            <Search size={14} className="shrink-0 text-[var(--ink-secondary)]" />
            <input type="search" className="w-full min-w-0" value={filter} aria-label="筛选目录"
              placeholder="筛选目录" onChange={e => { setFilter(e.target.value); setHighlighted('') }} />
          </label>
        </div>

        <div className="flex min-h-0 flex-1 flex-col sm:flex-row">
          <nav aria-label="快捷入口"
            className="flex shrink-0 gap-1 overflow-auto bg-[var(--bg-canvas)] p-2 sm:w-40 sm:flex-col sm:p-3">
            <button type="button" className="fx-btn justify-start" onClick={() => loadPath('')} aria-pressed={!current}>
              <HardDrive size={15} />全部磁盘
            </button>
            {listing?.quick_dirs.map(dir => (
              <button key={dir.path} type="button" className="fx-btn max-w-40 justify-start" aria-pressed={dir.path === current}
                title={dir.path} onClick={() => loadPath(dir.path)}>
                <Folder size={15} className="shrink-0" /><span className="truncate">{dir.label}</span>
              </button>
            ))}
          </nav>

          <div className="fx-scroll p-3" aria-busy={loading}>
            {error && <p role="alert" className="fx-error mb-2">{error}</p>}
            {loading || !dirs.length ? (
              <p className="fx-sub grid h-full place-items-center text-center" role="status">
                {loading ? '正在读取目录…' : query ? '没有匹配的子文件夹' : current ? '没有子文件夹，可直接选择当前目录' : '没有可显示的目录'}
              </p>
            ) : (
              <ul className="grid gap-1.5 sm:grid-cols-2">
                {dirs.map(dir => (
                  <li key={dir.path} className="flex min-w-0 rounded-lg border border-[var(--border-subtle)]">
                    <button type="button" className="fx-btn min-w-0 flex-1 justify-start py-2.5" title={dir.path}
                      aria-pressed={highlighted === dir.path} onClick={() => setHighlighted(dir.path)}
                      onDoubleClick={() => loadPath(dir.path)}>
                      {dir.is_drive ? <HardDrive size={16} className="shrink-0 text-[var(--cobalt)]" /> :
                        <Folder size={16} className="shrink-0 text-[var(--amber)]" />}
                      <span className="truncate">{dir.name}</span>
                    </button>
                    <button type="button" className="fx-btn fx-icon" aria-label={'进入 ' + dir.name}
                      onClick={() => loadPath(dir.path)} title="进入此文件夹">
                      <ChevronRight size={15} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
        <footer className="fx-footer flex-wrap">
          <div className="min-w-0 basis-full sm:flex-1">
            <p className="fx-sub">单击选中，双击或点右箭头进入</p>
            <p className="fx-location truncate text-[12px]" role="status" title={chosen || '请先选择目录'}>
              {loading ? '正在读取目录…' : chosen || '尚未选择目录'}
            </p>
          </div>
          <div className="ml-auto flex items-center gap-2">
            <button type="button" className="fx-btn" onClick={onClose}>取消</button>
            <button type="button" className="fx-btn fx-main" disabled={!chosen || loading} onClick={() => select(chosen)}>
              <Check size={15} />选择此文件夹
            </button>
          </div>
        </footer>
      </fieldset>
    </Dialog>
  )
}
