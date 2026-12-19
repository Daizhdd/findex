import { useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'
import { Check, ChevronDown, Plus, Star, X } from 'lucide-react'
import type { SmartCollectionRules, TagItem } from '../types'
import { CATEGORY_STYLE, formatBytes } from '../utils'
import {
  countAdvancedRules,
  createRulesDraft,
  evaluateRulesDraft,
  hasAdvancedRules,
  isExactMbText,
  type ExtendedSmartCollectionRules,
  type RuleFieldErrors,
  type RulesDraft,
  type TriState,
} from './collectionRulesModel'

const BASE_CATEGORIES = Object.keys(CATEGORY_STYLE)
const PROJECT_OPTS: readonly [TriState, string][] = [['any', '不限'], ['no', '仅文件'], ['yes', '仅工程']]
const TAG_OPTS: readonly [TriState, string][] = [['any', '不限'], ['yes', '有标签'], ['no', '无标签']]
const NOTE_OPTS: readonly [TriState, string][] = [['any', '不限'], ['yes', '有备注'], ['no', '无备注']]
const CHIP_BASE = 'inline-flex max-w-full items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[12px] transition-colors'
const CHIP_ON = 'border-[var(--accent)] bg-[var(--accent-soft)] font-medium text-[var(--accent)]'
const CHIP_OFF = 'border-[var(--border-subtle)] bg-[var(--bg-canvas)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]'

const invalidBorder = (invalid: boolean) => (invalid ? { borderColor: 'var(--crimson)' } : undefined)

function TriGroup({ id, label, value, options, onSelect }: {
  id: string; label: string; value: TriState
  options: readonly [TriState, string][]; onSelect: (next: TriState) => void
}) {
  return (
    <div className="min-w-0 space-y-1">
      <span id={id} className="fx-label">{label}</span>
      <div className="fx-options" role="group" aria-labelledby={id}>
        {options.map(([opt, text]) => (
          <button key={opt} type="button" className="fx-btn flex-1" aria-pressed={value === opt} onClick={() => onSelect(opt)}>
            {text}
          </button>
        ))}
      </div>
    </div>
  )
}

export function CollectionRulesEditor({ initial, tags, onChange }: {
  initial: SmartCollectionRules
  tags: TagItem[]
  onChange: (rules: SmartCollectionRules, error: string) => void
}) {
  const id = useId()
  const baseRef = useRef<ExtendedSmartCollectionRules>(initial as ExtendedSmartCollectionRules)
  const [draft, setDraft] = useState<RulesDraft>(() => createRulesDraft(initial))
  const draftRef = useRef<RulesDraft>(draft)
  const [fieldErrors, setFieldErrors] = useState<RuleFieldErrors>({})
  const [moreOpen, setMoreOpen] = useState<boolean>(() => hasAdvancedRules(initial))
  const [tagInput, setTagInput] = useState('')

  const commit = (updater: (prev: RulesDraft) => RulesDraft) => {
    const next = updater(draftRef.current)
    draftRef.current = next
    setDraft(next)
    const result = evaluateRulesDraft(next, baseRef.current)
    setFieldErrors(result.fieldErrors)
    onChange(result.rules, result.error)
  }

  const extraCategories = useMemo(() => draft.categories.filter((c) => !(c in CATEGORY_STYLE)), [draft.categories])
  const knownTagNames = useMemo(() => new Set(tags.map((t) => t.name)), [tags])
  const orphanTagNames = useMemo(() => draft.tagNames.filter((n) => !knownTagNames.has(n)), [draft.tagNames, knownTagNames])
  const advancedCount = countAdvancedRules(draft)

  const toggleCategory = (cat: string) =>
    commit((p) => ({ ...p, categories: p.categories.includes(cat) ? p.categories.filter((c) => c !== cat) : [...p.categories, cat] }))

  const toggleTag = (name: string) =>
    commit((p) => {
      const exists = p.tagNames.includes(name)
      const tagNames = exists ? p.tagNames.filter((t) => t !== name) : [...p.tagNames, name]
      return { ...p, tagNames, hasTags: !exists && p.hasTags === 'no' ? 'any' : p.hasTags }
    })

  const addCustomTag = () => {
    const name = tagInput.trim()
    if (!name) return
    setTagInput('')
    commit((p) => ({
      ...p,
      tagNames: p.tagNames.includes(name) ? p.tagNames : [...p.tagNames, name],
      hasTags: p.hasTags === 'no' ? 'any' : p.hasTags,
    }))
  }

  const onTagKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
      e.preventDefault()
      addCustomTag()
    }
  }

  const minPreserved = !draft.minSizeTouched && baseRef.current.min_size != null && !isExactMbText(baseRef.current.min_size, draft.minSizeText)
  const maxPreserved = !draft.maxSizeTouched && baseRef.current.max_size != null && !isExactMbText(baseRef.current.max_size, draft.maxSizeText)
  const sizeInvalid = Boolean(fieldErrors.sizeRange)

  return (
    <div className="min-w-0 space-y-3.5">
      <div className="space-y-1.5">
        <span id={`${id}-cats`} className="fx-label">限定分类（可多选，留空不限）</span>
        <div role="group" aria-labelledby={`${id}-cats`} className="flex flex-wrap gap-1.5">
          {[...BASE_CATEGORIES, ...extraCategories].map((cat) => {
            const style = CATEGORY_STYLE[cat]
            const active = draft.categories.includes(cat)
            return (
              <button key={cat} type="button" aria-pressed={active} onClick={() => toggleCategory(cat)}
                className={`${CHIP_BASE} ${active ? CHIP_ON : CHIP_OFF}`}>
                <span className="size-2 shrink-0 rounded-full" style={{ backgroundColor: style?.colorVar ?? 'var(--ink-muted)' }} aria-hidden="true" />
                <span className="truncate">{style ? style.label : cat}</span>
              </button>
            )
          })}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="min-w-0 space-y-1">
          <label htmlFor={`${id}-exts`} className="fx-label">扩展名（逗号或空格分隔）</label>
          <input id={`${id}-exts`} type="text" autoComplete="off" spellCheck={false} value={draft.extsText}
            onChange={(e) => commit((p) => ({ ...p, extsText: e.target.value, extsTouched: true }))}
            placeholder=".pdf, .docx, .blend" aria-invalid={Boolean(fieldErrors.exts)}
            style={invalidBorder(Boolean(fieldErrors.exts))} className="fx-field w-full" />
        </div>
        <div className="min-w-0 space-y-1">
          <label htmlFor={`${id}-name`} className="fx-label">文件名包含</label>
          <input id={`${id}-name`} type="text" value={draft.nameContains}
            onChange={(e) => commit((p) => ({ ...p, nameContains: e.target.value }))}
            placeholder="例如：发票、方案、2026" className="fx-field w-full" />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="min-w-0 space-y-1">
          <label htmlFor={`${id}-min`} className="fx-label">最小体积 (MB)</label>
          <input id={`${id}-min`} type="text" inputMode="decimal" autoComplete="off" spellCheck={false} value={draft.minSizeText}
            onChange={(e) => commit((p) => ({ ...p, minSizeText: e.target.value, minSizeTouched: true }))}
            placeholder="不限，0 有效" aria-invalid={Boolean(fieldErrors.minSize || sizeInvalid)}
            style={invalidBorder(Boolean(fieldErrors.minSize || sizeInvalid))} className="fx-field font-mono-num w-full" />
          {minPreserved && <p className="fx-sub text-[11px]">保留原值 {formatBytes(baseRef.current.min_size!)}</p>}
        </div>
        <div className="min-w-0 space-y-1">
          <label htmlFor={`${id}-max`} className="fx-label">最大体积 (MB)</label>
          <input id={`${id}-max`} type="text" inputMode="decimal" autoComplete="off" spellCheck={false} value={draft.maxSizeText}
            onChange={(e) => commit((p) => ({ ...p, maxSizeText: e.target.value, maxSizeTouched: true }))}
            placeholder="不限，0 有效" aria-invalid={Boolean(fieldErrors.maxSize || sizeInvalid)}
            style={invalidBorder(Boolean(fieldErrors.maxSize || sizeInvalid))} className="fx-field font-mono-num w-full" />
          {maxPreserved && <p className="fx-sub text-[11px]">保留原值 {formatBytes(baseRef.current.max_size!)}</p>}
        </div>
        <div className="min-w-0 space-y-1">
          <label htmlFor={`${id}-days`} className="fx-label">最近修改 (天)</label>
          <input id={`${id}-days`} type="text" inputMode="numeric" autoComplete="off" spellCheck={false} value={draft.daysText}
            onChange={(e) => commit((p) => ({ ...p, daysText: e.target.value }))}
            placeholder="不限，正整数" aria-invalid={Boolean(fieldErrors.days)}
            style={invalidBorder(Boolean(fieldErrors.days))} className="fx-field font-mono-num w-full" />
        </div>
      </div>

      <div className="grid grid-cols-1 items-end gap-3 sm:grid-cols-[1fr_auto]">
        <TriGroup id={`${id}-kind`} label="条目类型" value={draft.onlyProjects} options={PROJECT_OPTS}
          onSelect={(onlyProjects) => commit((p) => ({ ...p, onlyProjects }))} />
        <label className="inline-flex min-h-[37px] cursor-pointer items-center gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-1.5 text-[12.5px] font-medium text-[var(--ink-primary)] select-none hover:border-[var(--border-strong)]">
          <input type="checkbox" checked={draft.onlyStarred} className="size-4 accent-[var(--accent)]"
            onChange={(e) => commit((p) => ({ ...p, onlyStarred: e.target.checked, onlyStarredTouched: true }))} />
          <Star size={14} aria-hidden="true" className={draft.onlyStarred ? 'fill-[var(--amber)] text-[var(--amber)]' : 'text-[var(--ink-muted)]'} />
          <span>仅星标</span>
        </label>
      </div>

      <div className="space-y-2.5">
        <button type="button" aria-expanded={moreOpen} aria-controls={`${id}-more`} onClick={() => setMoreOpen((v) => !v)}
          className="flex w-full items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-3 py-2 text-left text-[12.5px] font-medium text-[var(--ink-primary)] transition-colors hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)]">
          <span className="flex min-w-0 items-center gap-2">
            <span>路径、标签与备注</span>
            {advancedCount > 0 && (
              <span className="rounded-full bg-[var(--accent-soft)] px-2 py-0.5 text-[11px] font-medium text-[var(--accent)]">
                已设 {advancedCount} 项
              </span>
            )}
          </span>
          <ChevronDown size={15} aria-hidden="true" className={`shrink-0 text-[var(--ink-secondary)] transition-transform ${moreOpen ? 'rotate-180' : ''}`} />
        </button>

        {moreOpen && (
          <div id={`${id}-more`} className="min-w-0 space-y-3.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3">
            <div className="min-w-0 space-y-1">
              <label htmlFor={`${id}-path`} className="fx-label">路径包含</label>
              <input id={`${id}-path`} type="text" value={draft.pathContains}
                onChange={(e) => commit((p) => ({ ...p, pathContains: e.target.value }))}
                placeholder="例如：项目/客户A 或 docs" className="fx-field w-full" />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <TriGroup id={`${id}-hastags`} label="标签状态" value={draft.hasTags} options={TAG_OPTS}
                onSelect={(hasTags) => commit((p) => ({ ...p, hasTags, tagNames: hasTags === 'no' ? [] : p.tagNames }))} />
              <TriGroup id={`${id}-hasnote`} label="备注状态" value={draft.hasNote} options={NOTE_OPTS}
                onSelect={(hasNote) => commit((p) => ({ ...p, hasNote }))} />
            </div>

            <div className="min-w-0 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-1">
                <span id={`${id}-tags`} className="fx-label">限定标签（任选其一）</span>
                <span className="fx-sub text-[11px]">
                  {draft.hasTags === 'no'
                    ? '已选「无标签」，点选具体标签将自动取消'
                    : draft.tagNames.length > 0 ? `已选 ${draft.tagNames.length} 个` : '命中任一标签即收录'}
                </span>
              </div>

              {(tags.length > 0 || orphanTagNames.length > 0) && (
                <div role="group" aria-labelledby={`${id}-tags`} className="flex max-h-36 flex-wrap gap-1.5 overflow-y-auto p-0.5">
                  {tags.map((tag) => {
                    const active = draft.tagNames.includes(tag.name)
                    return (
                      <button key={tag.id} type="button" aria-pressed={active} onClick={() => toggleTag(tag.name)} title={tag.name}
                        className={`${CHIP_BASE} ${active ? CHIP_ON : 'border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)]'}`}>
                        <span className="size-2 shrink-0 rounded-full" style={{ backgroundColor: tag.color }} aria-hidden="true" />
                        <span className="truncate">{tag.name}</span>
                        {active && <Check size={12} aria-hidden="true" className="shrink-0" />}
                      </button>
                    )
                  })}
                  {orphanTagNames.map((name) => (
                    <button key={`orphan:${name}`} type="button" onClick={() => toggleTag(name)}
                      title={`${name}（不在当前标签列表中，点击移除）`} aria-label={`移除规则标签 ${name}`}
                      className={`${CHIP_BASE} border-dashed border-[var(--accent)] bg-[var(--accent-soft)] font-medium text-[var(--accent)] hover:opacity-85`}>
                      <span className="truncate">{name}</span>
                      <span className="shrink-0 text-[10.5px] opacity-75">未列出</span>
                      <X size={12} aria-hidden="true" className="shrink-0" />
                    </button>
                  ))}
                </div>
              )}

              <div className="flex items-center gap-2">
                <input type="text" aria-label="按完整标签名添加" value={tagInput}
                  onChange={(e) => setTagInput(e.target.value)} onKeyDown={onTagKeyDown}
                  placeholder="输入完整标签名（支持空格和逗号），回车添加" className="fx-field min-w-0 flex-1" />
                <button type="button" onClick={addCustomTag} disabled={!tagInput.trim()} className="fx-btn fx-outline shrink-0">
                  <Plus size={14} aria-hidden="true" />添加
                </button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
