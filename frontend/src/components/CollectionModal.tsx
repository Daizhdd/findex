import { useState } from 'react'
import { Sparkles, X } from 'lucide-react'
import { api } from '../api'
import type { SmartCollectionRules } from '../types'
import { CATEGORY_STYLE } from '../utils'

interface CollectionModalProps {
  onClose: () => void
  onCreated: () => void
}

const ALL_CATS = Object.keys(CATEGORY_STYLE)

export function CollectionModal({ onClose, onCreated }: CollectionModalProps) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [selectedCats, setSelectedCats] = useState<string[]>([])
  const [extsInput, setExtsInput] = useState('')
  const [nameContains, setNameContains] = useState('')
  const [minSizeMB, setMinSizeMB] = useState('')
  const [daysInput, setDaysInput] = useState('')
  const [onlyProjects, setOnlyProjects] = useState<'any' | 'yes' | 'no'>('any')
  const [previewCount, setPreviewCount] = useState<number | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const buildRules = (): SmartCollectionRules => {
    const exts = extsInput
      .split(/[,，\s]+/)
      .map((s) => s.trim())
      .filter(Boolean)
    const minBytes = minSizeMB.trim() ? Math.round(Number(minSizeMB) * 1024 * 1024) : null
    const days = daysInput.trim() ? Math.round(Number(daysInput)) : null
    return {
      categories: selectedCats,
      exts,
      name_contains: nameContains.trim(),
      min_size: minBytes && !Number.isNaN(minBytes) ? minBytes : null,
      modified_within_days: days && !Number.isNaN(days) ? days : null,
      only_projects: onlyProjects === 'any' ? null : onlyProjects === 'yes',
    }
  }

  const toggleCat = (cat: string) => {
    setSelectedCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat],
    )
  }

  const handlePreview = async () => {
    try {
      const res = await api.previewCollection({
        name: name || '预览',
        icon: 'sparkles',
        description,
        rules: buildRules(),
      })
      setPreviewCount(res.total)
    } catch {
      setPreviewCount(0)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setError('请给智能合集起个名字')
      return
    }
    setSubmitting(true)
    setError('')
    try {
      await api.createCollection({
        name: name.trim(),
        icon: 'sparkles',
        description: description.trim(),
        rules: buildRules(),
      })
      onCreated()
      onClose()
    } catch (err) {
      setError(err instanceof Error ? err.message : '创建失败')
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
            <Sparkles className="w-4 h-4 text-[var(--accent)]" />
            <h3 className="font-display text-[17px] font-semibold text-[var(--ink-primary)]">
              新建虚拟智能合集
            </h3>
          </div>
          <button
            onClick={onClose}
            className="p-1 rounded-lg hover:bg-[var(--bg-hover)] text-[var(--ink-muted)] cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4 max-h-[80vh] overflow-y-auto">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                合集名称 *
              </label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="例如：我的发票 PDF"
                className="w-full h-9 px-3 rounded-lg text-[13px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
                autoFocus
              />
            </div>
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                简短说明（可选）
              </label>
              <input
                type="text"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="符合规则自动入组"
                className="w-full h-9 px-3 rounded-lg text-[13px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
              限定分类（可多选，留空不限）
            </label>
            <div className="flex flex-wrap gap-1.5">
              {ALL_CATS.map((cat) => {
                const active = selectedCats.includes(cat)
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => toggleCat(cat)}
                    className={`px-2.5 py-1 rounded-lg text-[12px] border transition-colors cursor-pointer ${
                      active
                        ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)] font-medium'
                        : 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)]'
                    }`}
                  >
                    {CATEGORY_STYLE[cat].label}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                扩展名过滤（逗号分隔）
              </label>
              <input
                type="text"
                value={extsInput}
                onChange={(e) => setExtsInput(e.target.value)}
                placeholder=".pdf, .docx, .blend"
                className="w-full h-9 px-3 rounded-lg text-[12.5px] font-mono-num bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              />
            </div>
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                文件名包含关键词
              </label>
              <input
                type="text"
                value={nameContains}
                onChange={(e) => setNameContains(e.target.value)}
                placeholder="例如：发票、方案、2026"
                className="w-full h-9 px-3 rounded-lg text-[12.5px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                最小体积 (MB)
              </label>
              <input
                type="number"
                min="0"
                step="0.5"
                value={minSizeMB}
                onChange={(e) => setMinSizeMB(e.target.value)}
                placeholder="不限"
                className="w-full h-9 px-3 rounded-lg text-[12.5px] font-mono-num bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              />
            </div>
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                最近 N 天修改
              </label>
              <input
                type="number"
                min="1"
                value={daysInput}
                onChange={(e) => setDaysInput(e.target.value)}
                placeholder="不限"
                className="w-full h-9 px-3 rounded-lg text-[12.5px] font-mono-num bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              />
            </div>
            <div className="space-y-1">
              <label className="block text-[12px] font-medium text-[var(--ink-primary)]">
                条目类型
              </label>
              <select
                value={onlyProjects}
                onChange={(e) => setOnlyProjects(e.target.value as 'any' | 'yes' | 'no')}
                className="w-full h-9 px-2.5 rounded-lg text-[12.5px] bg-[var(--bg-canvas)] border border-[var(--border-subtle)] text-[var(--ink-primary)] focus:outline-none focus:border-[var(--accent)]"
              >
                <option value="any">文件与工程均可</option>
                <option value="no">仅普通文件</option>
                <option value="yes">仅折叠工程</option>
              </select>
            </div>
          </div>

          {error && (
            <div className="p-2.5 rounded-lg bg-[var(--crimson-soft)] text-[var(--crimson)] text-[12px]">
              {error}
            </div>
          )}

          <div className="pt-2 flex items-center justify-between gap-2 border-t border-[var(--border-subtle)]">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={handlePreview}
                className="h-9 px-3 rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] hover:bg-[var(--bg-hover)] text-[12px] text-[var(--ink-primary)] cursor-pointer"
              >
                预览命中数
              </button>
              {previewCount !== null && (
                <span className="text-[12px] font-mono-num text-[var(--forest)] font-medium">
                  命中 {previewCount} 项
                </span>
              )}
            </div>
            <div className="flex items-center gap-2">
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
                className="h-9 px-4 rounded-lg bg-[var(--accent)] hover:bg-[var(--accent-hover)] text-white text-[13px] font-medium cursor-pointer disabled:opacity-50"
              >
                {submitting ? '保存中...' : '创建智能合集'}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
