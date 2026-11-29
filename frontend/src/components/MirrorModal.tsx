import { useState } from 'react'
import { CheckCircle2, FolderOpen, FolderOutput, ShieldCheck, X } from 'lucide-react'
import { api } from '../api'
import type { NavSection } from '../types'
import { FolderPickerModal } from './FolderPickerModal'

interface MirrorModalProps {
  activeNav: NavSection
  onClose: () => void
  onExported: () => void
}

export function MirrorModal({ activeNav, onClose, onExported }: MirrorModalProps) {
  const [targetDir, setTargetDir] = useState('')
  const [mode, setMode] = useState<'shortcut' | 'hardlink'>('shortcut')
  const [groupBy, setGroupBy] = useState<'category' | 'tag' | 'flat'>('category')
  const [cleanPrevious, setCleanPrevious] = useState(true)
  const [showFolderPicker, setShowFolderPicker] = useState(false)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<{
    target_dir: string
    hardlinks_created: number
    shortcuts_created: number
    cleaned_previous: number
    total_exported: number
  } | null>(null)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!targetDir.trim()) {
      setError('请指定导出镜像的目标文件夹路径')
      return
    }
    setExporting(true)
    setError('')
    setResult(null)
    try {
      const res = await api.exportMirror({
        target_dir: targetDir.trim(),
        mode,
        group_by: groupBy,
        collection_id: activeNav.type === 'collection' ? activeNav.collectionId : null,
        category: activeNav.type === 'category' ? activeNav.category : null,
        mount_id: activeNav.type === 'mount' ? activeNav.mountId : null,
        clean_previous: cleanPrevious,
      })
      setResult(res)
      onExported()
    } catch (err) {
      setError(err instanceof Error ? err.message : '镜像导出失败')
    } finally {
      setExporting(false)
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
            <FolderOutput className="w-4 h-4 text-[var(--accent)]" />
            <h3 className="font-display text-[17px] font-semibold text-[var(--ink-primary)]">
              导出 Windows 无损分类镜像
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
              在指定新目录里生成分类后的链接视图，让你在资源管理器也能整整齐齐逛文件。原文件纹丝不动、零额外占用空间、绝不破坏原引用！
            </span>
          </div>

          <div className="space-y-1.5">
            <label className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
              镜像输出目录（建议单独新建文件夹）
            </label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                value={targetDir}
                onChange={(e) => setTargetDir(e.target.value)}
                placeholder="例如：D:\Findex_Mirror（点击右侧浏览或输入新目录）"
                className="flex-1 min-w-0 h-10 px-3 rounded-lg text-[13px] font-mono-num bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              />
              <button
                type="button"
                onClick={() => setShowFolderPicker(true)}
                className="h-10 px-3.5 shrink-0 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] hover:border-[var(--accent)] text-[12.5px] font-medium text-[var(--ink-primary)] inline-flex items-center gap-1.5 transition-colors cursor-pointer"
              >
                <FolderOpen className="w-4 h-4 text-[var(--accent)]" />
                <span>浏览</span>
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setMode('shortcut')}
              className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                mode === 'shortcut'
                  ? 'border-[var(--accent)] bg-[var(--accent-soft)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)]'
              }`}
            >
              <div className="text-[13px] font-medium text-[var(--ink-primary)]">
                快捷方式 (.lnk)
              </div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-1">
                支持跨盘符与折叠工程目录，兼容性最稳（推荐）
              </div>
            </button>
            <button
              type="button"
              onClick={() => setMode('hardlink')}
              className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                mode === 'hardlink'
                  ? 'border-[var(--accent)] bg-[var(--accent-soft)]'
                  : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)]'
              }`}
            >
              <div className="text-[13px] font-medium text-[var(--ink-primary)]">
                同盘硬链接 (Hardlink)
              </div>
              <div className="text-[11px] text-[var(--ink-muted)] mt-1">
                像真实文件一样预览缩略图，跨盘/工程自动降级为快捷方式
              </div>
            </button>
          </div>

          <div className="space-y-1.5">
            <label className="block text-[12.5px] font-medium text-[var(--ink-primary)]">
              目录组织方式
            </label>
            <div className="grid grid-cols-3 gap-2">
              {[
                { val: 'category', label: '按虚拟分类' },
                { val: 'tag', label: '按标签分文件夹' },
                { val: 'flat', label: '平铺在同一层' },
              ].map((opt) => (
                <button
                  key={opt.val}
                  type="button"
                  onClick={() => setGroupBy(opt.val as 'category' | 'tag' | 'flat')}
                  className={`h-9 rounded-lg border text-[12px] cursor-pointer ${
                    groupBy === opt.val
                      ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)] font-medium'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)]'
                  }`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <label className="flex items-center gap-2 text-[12.5px] text-[var(--ink-secondary)] cursor-pointer">
            <input
              type="checkbox"
              checked={cleanPrevious}
              onChange={(e) => setCleanPrevious(e.target.checked)}
              className="accent-[var(--accent)]"
            />
            <span>同步前清理上次由拾序生成的旧链接（绝不删除你自己放入的文件）</span>
          </label>

          {error && (
            <div className="p-2.5 rounded-lg bg-[var(--crimson-soft)] text-[var(--crimson)] text-[12px]">
              {error}
            </div>
          )}

          {result && (
            <div className="p-3.5 rounded-xl border border-[var(--forest)]/30 bg-[var(--forest-soft)] text-[12.5px] space-y-1">
              <div className="flex items-center gap-1.5 font-medium text-[var(--forest)]">
                <CheckCircle2 className="w-4 h-4" />
                <span>导出完成！共生成 {result.total_exported} 个无损入口</span>
              </div>
              <div className="text-[11.5px] text-[var(--ink-secondary)] font-mono-num">
                硬链接 {result.hardlinks_created} 个 · 快捷方式 {result.shortcuts_created} 个 ·
                输出目录：{result.target_dir}
              </div>
            </div>
          )}

          <div className="pt-2 flex items-center justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 px-4 rounded-lg border border-[var(--border-subtle)] text-[13px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] cursor-pointer"
            >
              关闭
            </button>
            <button
              type="submit"
              disabled={exporting}
              className="h-9 px-4 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[13px] font-medium cursor-pointer disabled:opacity-50"
            >
              {exporting ? '正在生成镜像...' : '立即生成无损镜像'}
            </button>
          </div>
        </form>
      </div>

      {showFolderPicker && (
        <FolderPickerModal
          title="选择镜像输出文件夹"
          initialPath={targetDir}
          onSelect={(chosen) => setTargetDir(chosen)}
          onClose={() => setShowFolderPicker(false)}
        />
      )}
    </div>
  )
}
