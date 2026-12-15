import { useId, useRef, useState } from 'react'
import { Sparkles, X } from 'lucide-react'
import { Dialog } from './Dialog'
import { api } from '../api'
import type { SmartCollectionRules } from '../types'
import { CATEGORY_STYLE } from '../utils'

interface CollectionModalProps {
  onClose: () => void
  onCreated: () => void
}

const ALL_CATS = Object.keys(CATEGORY_STYLE)

export function CollectionModal({ onClose, onCreated }: CollectionModalProps) {
  const prefix = useId()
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

  const [previewing, setPreviewing] = useState(false)
  const revision = useRef(0)
  const clearPreview = () => {
    revision.current++
    setPreviewCount(null)
    setPreviewing(false)
    setError('')
  }

  const toggleCat = (cat: string) => {
    clearPreview()
    setSelectedCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat],
    )
  }

  const handlePreview = async () => {
    clearPreview()
    const ticket = revision.current
    setPreviewing(true)
    try {
      const res = await api.previewCollection({
        name: name || '预览',
        icon: 'sparkles',
        description,
        rules: buildRules(),
      })
      if (ticket === revision.current) setPreviewCount(res.total)
    } catch (err) {
      if (ticket === revision.current) setError(err instanceof Error ? err.message : '预览失败，请重试')
    } finally {
      if (ticket === revision.current) setPreviewing(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (submitting) return
    clearPreview()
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
    <>
      <Dialog kind="form" label="新建虚拟智能合集" onClose={onClose} locked={submitting}>
        <header className="fx-header">
          <div className="flex min-w-0 items-center gap-2.5">
            <Sparkles size={18} className="shrink-0 text-[var(--accent)]" />
            <h2>新建虚拟智能合集</h2>
          </div>
          <button type="button" onClick={onClose} disabled={submitting} aria-label="关闭智能合集" className="fx-btn fx-icon">
            <X size={18} />
          </button>
        </header>

        <form onChange={clearPreview} onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
          <div className="fx-scroll">
            <fieldset disabled={submitting} className="min-w-0 space-y-4 px-5 py-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label htmlFor={prefix + '-name'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    合集名称 *
                  </label>
                  <input
                    type="text"
                    id={prefix + '-name'} maxLength={60} value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="例如：我的发票 PDF"
                    className="fx-field w-full"
                    data-initial
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor={prefix + '-description'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    简短说明（可选）
                  </label>
                  <input
                    type="text"
                    id={prefix + '-description'} value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="符合规则自动入组"
                    className="fx-field w-full"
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
                        aria-pressed={active}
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
                  <label htmlFor={prefix + '-extsInput'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    扩展名过滤（逗号分隔）
                  </label>
                  <input
                    type="text"
                    id={prefix + '-extsInput'} value={extsInput}
                    onChange={(e) => setExtsInput(e.target.value)}
                    placeholder=".pdf, .docx, .blend"
                    className="fx-field w-full"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor={prefix + '-nameContains'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    文件名包含关键词
                  </label>
                  <input
                    type="text"
                    id={prefix + '-nameContains'} value={nameContains}
                    onChange={(e) => setNameContains(e.target.value)}
                    placeholder="例如：发票、方案、2026"
                    className="fx-field w-full"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1">
                  <label htmlFor={prefix + '-minSizeMB'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    最小体积 (MB)
                  </label>
                  <input
                    type="number"
                    min="0"
                    step="0.5"
                    id={prefix + '-minSizeMB'} value={minSizeMB}
                    onChange={(e) => setMinSizeMB(e.target.value)}
                    placeholder="不限"
                    className="fx-field w-full"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor={prefix + '-daysInput'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    最近 N 天修改
                  </label>
                  <input
                    type="number"
                    min="1"
                    id={prefix + '-daysInput'} value={daysInput}
                    onChange={(e) => setDaysInput(e.target.value)}
                    placeholder="不限"
                    className="fx-field w-full"
                  />
                </div>
                <div className="space-y-1">
                  <label htmlFor={prefix + '-onlyProjects'} className="block text-[12px] font-medium text-[var(--ink-primary)]">
                    条目类型
                  </label>
                  <select
                    id={prefix + '-onlyProjects'} value={onlyProjects}
                    onChange={(e) => setOnlyProjects(e.target.value as 'any' | 'yes' | 'no')}
                    className="fx-field w-full"
                  >
                    <option value="any">文件与工程均可</option>
                    <option value="no">仅普通文件</option>
                    <option value="yes">仅折叠工程</option>
                  </select>
                </div>
              </div>
            </fieldset>
          </div>
          {error && <p role="alert" className="fx-error mx-4 mb-3 max-h-[24dvh] overflow-auto">{error}</p>}
          <footer className="fx-footer flex-wrap">
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="fx-btn fx-outline" disabled={submitting || previewing} onClick={handlePreview}>
                {previewing ? '预览中…' : '预览命中数'}
              </button>
              {previewCount !== null && (
                <span role="status" className="fx-sub">命中 {previewCount} 项</span>
              )}
            </div>
            <div className="ml-auto flex items-center gap-2">
              <button type="button" className="fx-btn" disabled={submitting} onClick={onClose}>取消</button>
              <button type="submit" disabled={submitting} className="fx-btn fx-main">
                {submitting ? '保存中…' : '创建智能合集'}
              </button>
            </div>
          </footer>
        </form>
      </Dialog>
    </>
  )
}
