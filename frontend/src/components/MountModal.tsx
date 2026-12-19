import { useEffect, useId, useState } from 'react'
import { FolderOpen, FolderPlus, ShieldCheck, X } from 'lucide-react'
import { Dialog } from './Dialog'
import { api } from '../api'
import type { ScanResult } from '../types'
import { FolderPickerModal } from './FolderPickerModal'
import { MountSyncModeControl, type SyncMode } from './MountSyncModeControl'

interface MountModalProps {
  onClose: () => void
  onCreated: (scan: ScanResult | null) => void
  defaultPath?: string
}

export function MountModal({ onClose, onCreated, defaultPath = '' }: MountModalProps) {
  const prefix = useId()
  const [path, setPath] = useState(defaultPath)
  const [name, setName] = useState('')
  const [foldProjects, setFoldProjects] = useState(true)
  const [syncMode, setSyncMode] = useState<SyncMode>('realtime')
  const [syncInterval, setSyncInterval] = useState(30)
  const [ignoreInput, setIgnoreInput] = useState('')
  const [quickDirs, setQuickDirs] = useState<{ label: string; path: string }[]>([])
  const [showFolderPicker, setShowFolderPicker] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api
      .getQuickDirs()
      .then(setQuickDirs)
      .catch(() => {})
  }, [])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (submitting) return
    if (!path.trim()) {
      setError('请输入本地文件夹完整路径')
      return
    }
    setSubmitting(true)
    setError('')
    try {
      const patterns = ignoreInput
        .split(/[,，\n]/)
        .map((s) => s.trim())
        .filter(Boolean)
      const { scan } = await api.createMount({
        path: path.trim(),
        name: name.trim() || undefined,
        fold_projects: foldProjects,
        ignore_patterns: patterns,
        sync_mode: syncMode,
        sync_interval_minutes: syncInterval,
      })
      onCreated(scan)
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : '挂载失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <>
      <Dialog kind="form" label="挂载本地目录（只读索引）" onClose={onClose} locked={submitting}>
        <header className="fx-header">
          <div className="flex min-w-0 items-center gap-2.5">
            <FolderPlus size={18} className="shrink-0 text-[var(--accent)]" />
            <h2>挂载本地目录（只读索引）</h2>
          </div>
          <button type="button" onClick={onClose} disabled={submitting} aria-label="关闭挂载" className="fx-btn fx-icon">
            <X size={18} />
          </button>
        </header>

        <form onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="fx-scroll">
            <fieldset disabled={submitting} className="min-w-0 space-y-4 px-5 py-4">
              <div className="p-3 rounded-xl bg-[var(--forest-soft)] text-[var(--forest)] text-[12px] flex items-start gap-2">
                <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
                <span>
                  拾序在本地建立索引，不移动、改名或修改原文件。
                </span>
              </div>

              <div className="space-y-2">
                <label htmlFor={prefix + '-path'} className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
                  本地文件夹路径 *
                </label>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    id={prefix + '-path'} value={path}
                    onChange={(e) => setPath(e.target.value)}
                    placeholder="点击右侧按钮选择，或粘贴路径..."
                    className="fx-field flex-1"
                    data-initial
                  />
                  <button
                    type="button"
                    onClick={() => setShowFolderPicker(true)}
                    className="h-10 px-3.5 shrink-0 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] hover:border-[var(--accent)] text-[12.5px] font-medium text-[var(--ink-primary)] inline-flex items-center gap-1.5 transition-colors cursor-pointer"
                  >
                    <FolderOpen className="w-4 h-4 text-[var(--accent)]" />
                    <span>浏览文件夹</span>
                  </button>
                </div>
                {quickDirs.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                    <span className="text-[11px] text-[var(--ink-secondary)]">快速填入：</span>
                    {quickDirs.map((q) => (
                      <button
                        key={q.path}
                        type="button"
                        onClick={() => setPath(q.path)}
                        aria-pressed={path === q.path}
                        title={q.path}
                        className={`px-2 py-0.5 rounded-md text-[11.5px] border transition-colors cursor-pointer ${
                          path === q.path
                            ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)] font-medium'
                            : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)]'
                        }`}
                      >
                        {q.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div className="space-y-1.5">
                <label htmlFor={prefix + '-name'} className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
                  显示别名（可选）
                </label>
                <input
                  type="text"
                  id={prefix + '-name'} value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="留空则默认使用文件夹名"
                  className="fx-field w-full"
                />
              </div>

              <div className="space-y-1.5">
                <label htmlFor={prefix + '-ignoreInput'} className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
                  额外忽略名称（逗号分隔，可选）
                </label>
                <input
                  type="text"
                  id={prefix + '-ignoreInput'} value={ignoreInput}
                  onChange={(e) => setIgnoreInput(e.target.value)}
                  placeholder="例如：*.bak, temp_cache, archive_old"
                  className="fx-field w-full"
                />
                <p className="text-[11px] text-[var(--ink-secondary)]">
                  已内置跳过 node_modules、.git、__pycache__、临时下载文件等噪声目录。
                </p>
              </div>

              <label className="flex items-start gap-2.5 p-3 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={foldProjects}
                  onChange={(e) => setFoldProjects(e.target.checked)}
                  className="mt-0.5 accent-[var(--accent)]"
                />
                <div className="text-[12.5px]">
                  <div className="font-medium text-[var(--ink-primary)]">
                    开启「工程目录智能折叠」保护（推荐）
                  </div>
                  <div className="text-[11.5px] text-[var(--ink-secondary)] mt-0.5">
                    遇到含 .git、package.json、pyproject.toml、独立绿色软件 (.exe+.dll)
                    的子目录时，自动折叠为一个项目卡片，避免内部散文件刷屏。
                  </div>
                </div>
              </label>

              <MountSyncModeControl
                variant="card"
                mode={syncMode}
                intervalMinutes={syncInterval}
                disabled={submitting}
                onChange={(mode, minutes) => {
                  setSyncMode(mode)
                  setSyncInterval(minutes)
                }}
              />
            </fieldset>
          </div>
          {error && <p role="alert" className="fx-error mx-4 mb-3 max-h-[24dvh] overflow-auto">{error}</p>}
          <footer className="fx-footer flex-wrap">
            <div className="ml-auto flex items-center gap-2">
              <button type="button" className="fx-btn" disabled={submitting} onClick={onClose}>取消</button>
              <button type="submit" disabled={submitting} className="fx-btn fx-main">
                {submitting ? '正在扫描索引…' : '确认挂载并扫描'}
              </button>
            </div>
          </footer>
        </form>
      </Dialog>

      {showFolderPicker && (
        <FolderPickerModal
          title="选择要挂载的本地文件夹"
          initialPath={path}
          onSelect={(chosen) => setPath(chosen)}
          onClose={() => setShowFolderPicker(false)}
        />
      )}
    </>
  )
}
