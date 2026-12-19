import { useId, useMemo, useRef, useState, type FormEvent } from 'react'
import { RotateCcw, SlidersHorizontal, X } from 'lucide-react'
import { Dialog } from './Dialog'
import {
  SIZE_UNITS,
  buildActiveFilterChips,
  type EntryFilters,
  createFilterDraft,
  getRecentStartDate,
  type SizeDraft,
  removeFilterKey,
  validateAndBuildFilters,
  type FilterDraft,
  type FilterValidationErrors,
  type SizeUnit,
  type TriState,
} from './entryFiltersModel'
import './EntryFilters.css'

export type { EntryFilters } from './entryFiltersModel'

const TRI_OPTIONS: readonly { value: TriState; label: string }[] = [
  { value: 'any', label: '不限' },
  { value: 'yes', label: '有' },
  { value: 'no', label: '无' },
]

export function EntryFilterDialog({
  value,
  onApply,
  onClose,
}: {
  value: EntryFilters
  onApply: (v: EntryFilters) => void
  onClose: () => void
}) {
  const id = useId()
  const [draft, setDraft] = useState<FilterDraft>(() => createFilterDraft(value))
  const [errors, setErrors] = useState<FilterValidationErrors>({})

  const extsRef = useRef<HTMLInputElement>(null)
  const minSizeRef = useRef<HTMLInputElement>(null)
  const maxSizeRef = useRef<HTMLInputElement>(null)
  const afterRef = useRef<HTMLInputElement>(null)
  const beforeRef = useRef<HTMLInputElement>(null)
  const today = getRecentStartDate(1)
  const preset7Active = draft.modifiedBefore === today && draft.modifiedAfter === getRecentStartDate(7)
  const preset30Active = draft.modifiedBefore === today && draft.modifiedAfter === getRecentStartDate(30)
  const hasDateValue = Boolean(draft.modifiedAfter || draft.modifiedBefore)
  const empty = !draft.exts && !draft.minSize.amount && !draft.maxSize.amount && !hasDateValue &&
    draft.hasTags === 'any' && draft.hasNote === 'any'

  const clearError = (field: 'exts' | 'size' | 'modified') => {
    setErrors((prev) => {
      if (!prev[field]) return prev
      const next = { ...prev, [field]: undefined }
      if (field === 'size') next.sizeTarget = undefined
      if (field === 'modified') next.modifiedTarget = undefined
      return next
    })
  }

  const applyRecentPreset = (days: number) => {
    const now = new Date()
    setDraft((prev) => ({
      ...prev,
      modifiedAfter: getRecentStartDate(days, now),
      modifiedBefore: getRecentStartDate(1, now),
    }))
    clearError('modified')
  }

  const clearDates = () => {
    setDraft((prev) => ({
      ...prev,
      modifiedAfter: '',
      modifiedBefore: '',
    }))
    if (afterRef.current) afterRef.current.value = ''
    if (beforeRef.current) beforeRef.current.value = ''
    clearError('modified')
  }

  const handleReset = () => {
    setDraft(createFilterDraft({}))
    setErrors({})
    if (afterRef.current) afterRef.current.value = ''
    if (beforeRef.current) beforeRef.current.value = ''
  }

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault()
    const afterBadInput = Boolean(afterRef.current?.validity.badInput)
    const beforeBadInput = Boolean(beforeRef.current?.validity.badInput)
    const result = validateAndBuildFilters(draft, { afterBadInput, beforeBadInput })
    if (!result.ok) {
      setErrors(result.errors)
      if (result.errors.exts) extsRef.current?.focus()
      else if (result.errors.size) {
        ;(result.errors.sizeTarget === 'max' ? maxSizeRef : minSizeRef).current?.focus()
      } else if (result.errors.modified) {
        ;(result.errors.modifiedTarget === 'before' ? beforeRef : afterRef).current?.focus()
      }
      return
    }
    setErrors({})
    onApply(result.value)
  }

  return (
    <Dialog kind="form" label="高级筛选" onClose={onClose}>
      <header className="fx-header">
        <div className="flex min-w-0 items-center gap-2.5">
          <SlidersHorizontal size={17} className="shrink-0 text-[var(--accent)]" aria-hidden="true" />
          <h2>高级筛选</h2>
        </div>
        <button type="button" onClick={onClose} aria-label="关闭高级筛选" className="fx-btn fx-icon">
          <X size={18} />
        </button>
      </header>

      <form noValidate onSubmit={handleSubmit} className="flex min-h-0 flex-1 flex-col">
        <div className="fx-scroll">
          <div className="ef-form-body">
            {/* Extensions */}
            <div className="ef-section">
              <div className="ef-label-row">
                <label htmlFor={`${id}-exts`} className="ef-label">扩展名</label>
                <span className="ef-hint">逗号或空格分隔，最多 32 个</span>
              </div>
              <input
                ref={extsRef}
                id={`${id}-exts`}
                type="text"
                autoComplete="off"
                spellCheck={false}
                data-initial
                value={draft.exts}
                onChange={(e) => {
                  const next = e.target.value
                  setDraft((prev) => ({ ...prev, exts: next }))
                  clearError('exts')
                }}
                placeholder="例如：pdf, xlsx, png"
                aria-invalid={Boolean(errors.exts)}
                aria-describedby={errors.exts ? `${id}-exts-err` : undefined}
                className={`fx-field w-full${errors.exts ? ' ef-field-invalid' : ''}`}
              />
              {errors.exts && (
                <p id={`${id}-exts-err`} role="alert" className="ef-inline-error">
                  {errors.exts}
                </p>
              )}
            </div>

            {/* File size */}
            <div className="ef-section">
              <span className="ef-label">文件大小</span>
              <div className="ef-pair">
                {(['minSize', 'maxSize'] as const).map((field) => {
                  const min = field === 'minSize'
                  const label = min ? '最小' : '最大'
                  const update = (patch: Partial<SizeDraft>) => {
                    setDraft((prev) => ({ ...prev, [field]: { ...prev[field], ...patch } }))
                    clearError('size')
                  }
                  return (
                    <div key={field} className="min-w-0">
                      <label htmlFor={id + field} className="ef-sublabel">{label}</label>
                      <div className="ef-size-group">
                        <input
                          ref={min ? minSizeRef : maxSizeRef} id={id + field}
                          type="text" inputMode="decimal" autoComplete="off" spellCheck={false}
                          value={draft[field].amount} placeholder="不限"
                          onChange={(e) => update({ amount: e.target.value })}
                          aria-invalid={Boolean(errors.size)}
                          aria-describedby={errors.size ? id + '-size-err' : undefined}
                          className={'fx-field ef-size-amount' + (errors.size ? ' ef-field-invalid' : '')}
                        />
                        <select
                          aria-label={label + '文件大小单位'} value={draft[field].unit}
                          onChange={(e) => update({ unit: e.target.value as SizeUnit })}
                          className="fx-field ef-size-unit"
                        >
                          {SIZE_UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
                        </select>
                      </div>
                    </div>
                  )
                })}
              </div>
              {errors.size && (
                <p id={`${id}-size-err`} role="alert" className="ef-inline-error">
                  {errors.size}
                </p>
              )}
            </div>

            {/* Modified time */}
            <div className="ef-section">
              <div className="ef-label-row">
                <span className="ef-label">修改时间</span>
                <div className="ef-presets" role="group" aria-label="修改时间快捷选择">
                  <button
                    type="button"
                    className="ef-preset"
                    aria-pressed={preset7Active}
                    onClick={() => applyRecentPreset(7)}
                  >
                    近 7 天
                  </button>
                  <button
                    type="button"
                    className="ef-preset"
                    aria-pressed={preset30Active}
                    onClick={() => applyRecentPreset(30)}
                  >
                    近 30 天
                  </button>
                  {hasDateValue && (
                    <button
                      type="button"
                      className="ef-preset ef-preset-clear"
                      onClick={clearDates}
                    >
                      清空
                    </button>
                  )}
                </div>
              </div>
              <div className="ef-pair">
                {(['modifiedAfter', 'modifiedBefore'] as const).map((field) => (
                  <div key={field} className="min-w-0">
                    <label htmlFor={id + field} className="ef-sublabel">
                      {field === 'modifiedAfter' ? '开始日期' : '结束日期'}（含当天）
                    </label>
                    <input
                      ref={field === 'modifiedAfter' ? afterRef : beforeRef}
                      id={id + field} type="date" min="0001-01-01" max="9999-12-31"
                      value={draft[field]}
                      onChange={(e) => {
                        const date = e.target.value
                        setDraft((prev) => ({ ...prev, [field]: date }))
                        clearError('modified')
                      }}
                      aria-invalid={Boolean(errors.modified)}
                      aria-describedby={errors.modified ? id + '-mod-err' : undefined}
                      className={'fx-field ef-date-input' + (errors.modified ? ' ef-field-invalid' : '')}
                    />
                  </div>
                ))}
              </div>
              {errors.modified && (
                <p id={`${id}-mod-err`} role="alert" className="ef-inline-error">
                  {errors.modified}
                </p>
              )}
            </div>

            {/* Tags & Notes */}
            <div className="ef-pair">
              {(['hasTags', 'hasNote'] as const).map((field) => (
                <div key={field} className="ef-section">
                  <span id={id + field} className="ef-label">{field === 'hasTags' ? '标签' : '备注'}</span>
                  <div className="fx-options" role="group" aria-labelledby={id + field}>
                    {TRI_OPTIONS.map((opt) => (
                      <button
                        key={opt.value} type="button" className="fx-btn flex-1"
                        aria-pressed={draft[field] === opt.value}
                        onClick={() => setDraft((prev) => ({ ...prev, [field]: opt.value }))}
                      >
                        {opt.label}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <footer className="fx-footer flex-wrap">
          <button
            type="button"
            className="fx-btn"
            disabled={empty && !errors.exts && !errors.size && !errors.modified}
            onClick={handleReset}
          >
            <RotateCcw size={14} aria-hidden="true" />
            重置
          </button>
          <div className="ml-auto flex items-center gap-2">
            <button type="button" className="fx-btn" onClick={onClose}>
              取消
            </button>
            <button type="submit" className="fx-btn fx-main">
              应用筛选
            </button>
          </div>
        </footer>
      </form>
    </Dialog>
  )
}

export function ActiveFilters({
  value,
  onChange,
}: {
  value: EntryFilters
  onChange: (v: EntryFilters) => void
}) {
  const chips = useMemo(() => buildActiveFilterChips(value), [value])
  if (chips.length === 0) return null

  return (
    <section className="ef-active-bar" aria-label="已应用筛选条件">
      <span className="ef-active-heading">
        <SlidersHorizontal size={13} aria-hidden="true" />
        已筛选
      </span>
      {chips.map((chip) => (
        <span key={chip.key} className="ef-chip" title={chip.title}>
          <span className="ef-chip-prefix">{chip.prefix}</span>
          <span className="ef-chip-value">{chip.text}</span>
          <button
            type="button"
            className="ef-chip-remove"
            aria-label={`移除筛选条件：${chip.prefix} ${chip.text}`}
            title="移除此条件"
            onClick={() => onChange(removeFilterKey(value, chip.key))}
          >
            <X size={12} aria-hidden="true" />
          </button>
        </span>
      ))}
      <button
        type="button"
        className="ef-clear-all"
        aria-label="清除全部筛选条件"
        onClick={() => onChange({})}
      >
        清除全部
      </button>
    </section>
  )
}
