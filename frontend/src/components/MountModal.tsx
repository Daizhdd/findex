import { useEffect, useState } from 'react'
import { FolderOpen, FolderPlus, ShieldCheck, X } from 'lucide-react'
import { api } from '../api'
import { FolderPickerModal } from './FolderPickerModal'

interface MountModalProps {
  onClose: () => void
  onCreated: () => void
  defaultPath?: string
}

export function MountModal({ onClose, onCreated, defaultPath = '' }: MountModalProps) {
  const [path, setPath] = useState(defaultPath)
  const [name, setName] = useState('')
  const [foldProjects, setFoldProjects] = useState(true)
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
      await api.createMount({
        path: path.trim(),
        name: name.trim() || undefined,
        fold_projects: foldProjects,
        ignore_patterns: patterns,
      })
      onCreated()
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : '挂载失败')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-black/40 backdrop-blur-[2px] flex items-center justify-center p-4">
      <div
        className="w-full max-w-lg rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] overflow-hidden animate-modal"
        style={{ boxShadow: 'var(--shadow-modal)' }}
      >
        <div className="px-5 py-4 border-b border-[var(--border-subtle)] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <FolderPlus className="w-4 h-4 text-[var(--accent)]" />
            <h3 className="font-display text-[17px] font-semibold text-[var(--ink-primary)]">
              挂载本地目录（只读索引）
            </h3>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          <div className="p-3 rounded-xl bg-[var(--forest-soft)] text-[var(--forest)] text-[12px] flex items-start gap-2">
            <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
            <span>
              拾序只读取文件元数据并在本地建立虚拟索引，绝不移动、改名或修改你的原始文件，不会破坏任何代码或软件引用。
            </span>
          </div>

          <div className="space-y-2">
            <label className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
              本地文件夹路径 *
            </label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={path}
                onChange={(e) => setPath(e.target.value)}
                placeholder="点击右侧按钮选择，或粘贴路径..."
                className="flex-1 min-w-0 h-10 px-3 rounded-lg text-[13px] font-mono-num bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
                autoFocus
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
                <span className="text-[11px] text-[var(--ink-muted)]">快速填入：</span>
                {quickDirs.map((q) => (
                  <button
                    key={q.path}
                    type="button"
                    onClick={() => setPath(q.path)}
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
            <label className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
              显示别名（可选）
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="留空则默认使用文件夹名"
              className="w-full h-9 px-3 rounded-lg text-[13px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
            />
          </div>

          <div className="space-y-1.5">
            <label className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
              额外忽略名称（逗号分隔，可选）
            </label>
            <input
              type="text"
              value={ignoreInput}
              onChange={(e) => setIgnoreInput(e.target.value)}
              placeholder="例如：*.bak, temp_cache, archive_old"
              className="w-full h-9 px-3 rounded-lg text-[12.5px] font-mono-num bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
            />
            <p className="text-[11px] text-[var(--ink-muted)]">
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
              <div className="text-[11.5px] text-[var(--ink-muted)] mt-0.5">
                遇到含 .git、package.json、pyproject.toml、独立绿色软件 (.exe+.dll)
                的子目录时，自动折叠为一个项目卡片，避免内部散文件刷屏。
              </div>
            </div>
          </label>

          {error && (
            <div className="p-2.5 rounded-lg bg-[var(--crimson-soft)] text-[var(--crimson)] text-[12px]">
              {error}
            </div>
          )}

          <div className="pt-2 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 px-4 rounded-lg border border-[var(--border-subtle)] text-[13px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              取消
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="h-9 px-4 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[13px] font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              {submitting ? '正在扫描索引...' : '确认挂载并扫描'}
            </button>
          </div>
        </form>
      </div>

      {showFolderPicker && (
        <FolderPickerModal
          title="选择要挂载的本地文件夹"
          initialPath={path}
          onSelect={(chosen) => setPath(chosen)}
          onClose={() => setShowFolderPicker(false)}
        />
      )}
    </div>
  )
}
