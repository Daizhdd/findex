export interface EntryFilters {
  exts?: string
  min_size?: number
  max_size?: number
  modified_after?: number
  modified_before?: number
  has_note?: boolean
  has_tags?: boolean
}

export type FilterKey = keyof EntryFilters
export type SizeUnit = 'B' | 'KB' | 'MB' | 'GB' | 'TB'
export type TriState = 'any' | 'yes' | 'no'

export const SIZE_UNITS: readonly SizeUnit[] = ['B', 'KB', 'MB', 'GB', 'TB']
export const SIZE_UNIT_MULTIPLIERS: Record<SizeUnit, number> = {
  B: 1,
  KB: 1024,
  MB: 1024 ** 2,
  GB: 1024 ** 3,
  TB: 1024 ** 4,
}

export const MAX_EXT_COUNT = 32
export const MAX_EXT_LENGTH = 32
const VALID_EXT_RE = /^[^.\s,，/\\:*?"<>|\x00-\x1f\x7f]{1,32}$/
const YMD_RE = /^(\d{4})-(\d{2})-(\d{2})$/
const DISPLAY_UNITS: readonly SizeUnit[] = ['TB', 'GB', 'MB', 'KB']

export interface SizeDraft {
  amount: string
  unit: SizeUnit
}

export interface FilterDraft {
  exts: string
  minSize: SizeDraft
  maxSize: SizeDraft
  modifiedAfter: string
  modifiedBefore: string
  hasTags: TriState
  hasNote: TriState
}

export interface FilterValidationErrors {
  exts?: string
  size?: string
  sizeTarget?: 'min' | 'max'
  modified?: string
  modifiedTarget?: 'after' | 'before'
}

export interface ActiveFilterChip {
  key: FilterKey
  prefix: string
  text: string
  title?: string
}

type ParseResult<T> = { ok: true; value: T } | { ok: false; error: string }

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

function pad4(n: number): string {
  return String(n).padStart(4, '0')
}

export function formatLocalYmd(d: Date): string {
  return `${pad4(d.getFullYear())}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`
}

function makeLocalDate(year: number, monthIndex: number, day: number): Date {
  const d = new Date(0)
  d.setFullYear(year, monthIndex, day)
  d.setHours(0, 0, 0, 0)
  return d
}

// Calendar arithmetic handles local days that cross a daylight-saving transition.
function localBound(ymd: string, end: boolean): number | undefined {
  const match = YMD_RE.exec(ymd)
  if (!match) return undefined
  const [year, month, day] = match.slice(1).map(Number)
  const date = makeLocalDate(year, month - 1, day)
  if (!year || formatLocalYmd(date) !== ymd) return undefined
  return (end ? makeLocalDate(year, month - 1, day + 1) : date).getTime() / 1000
}

function dateLabel(sec: number, end: boolean): string {
  return formatLocalYmd(new Date(sec * 1000 - (end ? 1 : 0)))
}

export function getRecentStartDate(days: number, now: Date = new Date()): string {
  const start = makeLocalDate(now.getFullYear(), now.getMonth(), now.getDate() - (days - 1))
  return formatLocalYmd(start)
}

export function decomposeBytes(bytes: number): { amount: string; unit: SizeUnit } {
  if (bytes === 0) return { amount: '0', unit: 'B' }
  for (const unit of DISPLAY_UNITS) {
    const mult = SIZE_UNIT_MULTIPLIERS[unit]
    if (bytes < mult) continue
    if (bytes % mult === 0) {
      return { amount: String(bytes / mult), unit }
    }
    const candidate = Math.round((bytes / mult) * 100) / 100
    if (candidate * mult === bytes) {
      return { amount: String(candidate), unit }
    }
  }
  return { amount: String(bytes), unit: 'B' }
}

export function formatFilterBytes(bytes: number): string {
  const { amount, unit } = decomposeBytes(bytes)
  if (unit === 'B') {
    return `${bytes.toLocaleString()} B`
  }
  return `${amount} ${unit}`
}

function sizeDraft(bytes?: number): SizeDraft {
  // Only use a larger unit when the displayed value round-trips exactly.
  return bytes === undefined ? { amount: '', unit: 'MB' } : decomposeBytes(bytes)
}

function boolToTriState(value?: boolean): TriState {
  if (value === true) return 'yes'
  if (value === false) return 'no'
  return 'any'
}

function triStateToBool(state: TriState): boolean | undefined {
  if (state === 'yes') return true
  if (state === 'no') return false
  return undefined
}

export function createFilterDraft(value: EntryFilters): FilterDraft {
  return {
    exts: value.exts?.split(',').join(', ') ?? '',
    minSize: sizeDraft(value.min_size),
    maxSize: sizeDraft(value.max_size),
    modifiedAfter: value.modified_after === undefined ? '' : dateLabel(value.modified_after, false),
    modifiedBefore: value.modified_before === undefined ? '' : dateLabel(value.modified_before, true),
    hasTags: boolToTriState(value.has_tags),
    hasNote: boolToTriState(value.has_note),
  }
}

function parseExtsInput(raw: string): ParseResult<string | undefined> {
  const trimmed = raw.trim()
  if (!trimmed) return { ok: true, value: undefined }
  const tokens = trimmed.split(/[,，\s]+/).filter(Boolean)
  if (!tokens.length) return { ok: true, value: undefined }

  const unique: string[] = []
  const seen = new Set<string>()
  for (const token of tokens) {
    const normalized = (token.startsWith('.') ? token.slice(1) : token).toLowerCase()
    if (!normalized) {
      return { ok: false, error: `扩展名「${token}」无效，请输入不带路径和额外点的扩展名` }
    }
    if (normalized.length > MAX_EXT_LENGTH) {
      return { ok: false, error: `扩展名「${token}」不能超过 ${MAX_EXT_LENGTH} 个字符` }
    }
    if (!VALID_EXT_RE.test(normalized)) {
      return { ok: false, error: `扩展名「${token}」包含非法字符（不支持路径符号或额外点）` }
    }
    if (!seen.has(normalized)) {
      seen.add(normalized)
      unique.push(normalized)
    }
  }
  if (unique.length > MAX_EXT_COUNT) {
    return { ok: false, error: `最多支持 ${MAX_EXT_COUNT} 个扩展名（当前 ${unique.length} 个）` }
  }
  return { ok: true, value: unique.join(',') }
}

export function parseSizeDraft(draft: SizeDraft, label: string): ParseResult<number | undefined> {
  const trimmed = draft.amount.trim()
  if (!trimmed) return { ok: true, value: undefined }

  if (draft.unit === 'B') {
    if (!/^\d+$/.test(trimmed)) {
      return { ok: false, error: `${label}以 B 为单位时请输入非负整数` }
    }
  }

  if (!/^\d+(?:\.\d+)?$/.test(trimmed)) {
    return { ok: false, error: `${label}请输入有效的非负数字` }
  }
  const num = Number(trimmed)
  if (!Number.isFinite(num) || num < 0) {
    return { ok: false, error: `${label}请输入有效的非负数字` }
  }
  const rawBytes = num * SIZE_UNIT_MULTIPLIERS[draft.unit]
  const bytes = Math.round(rawBytes)
  if (!Number.isSafeInteger(bytes) || bytes < 0 || rawBytes > Number.MAX_SAFE_INTEGER) {
    return { ok: false, error: `${label}超出支持的大小上限` }
  }
  return { ok: true, value: bytes }
}

export function parseDateDraft(
  draft: string,
  bound: 'after' | 'before',
  badInput = false,
): ParseResult<number | undefined> {
  const label = bound === 'after' ? '开始日期' : '结束日期'
  if (badInput) {
    return { ok: false, error: `请输入有效的${label}` }
  }
  if (!draft) return { ok: true, value: undefined }
  const sec = localBound(draft, bound === 'before')
  return sec === undefined ? { ok: false, error: '请输入有效的' + label } : { ok: true, value: sec }
}

export function validateAndBuildFilters(
  draft: FilterDraft,
  options?: { afterBadInput?: boolean; beforeBadInput?: boolean },
): { ok: true; value: EntryFilters } | { ok: false; errors: FilterValidationErrors } {
  const errors: FilterValidationErrors = {}

  const extsRes = parseExtsInput(draft.exts)
  if (!extsRes.ok) errors.exts = extsRes.error

  const minRes = parseSizeDraft(draft.minSize, '文件大小下限')
  const maxRes = parseSizeDraft(draft.maxSize, '文件大小上限')
  if (!minRes.ok) {
    errors.size = minRes.error
    errors.sizeTarget = 'min'
  } else if (!maxRes.ok) {
    errors.size = maxRes.error
    errors.sizeTarget = 'max'
  } else if (
    minRes.value !== undefined &&
    maxRes.value !== undefined &&
    minRes.value > maxRes.value
  ) {
    errors.size = '文件大小下限不能大于文件大小上限'
    errors.sizeTarget = 'min'
  }

  const afterRes = parseDateDraft(draft.modifiedAfter, 'after', options?.afterBadInput)
  const beforeRes = parseDateDraft(draft.modifiedBefore, 'before', options?.beforeBadInput)
  if (!afterRes.ok) {
    errors.modified = afterRes.error
    errors.modifiedTarget = 'after'
  } else if (!beforeRes.ok) {
    errors.modified = beforeRes.error
    errors.modifiedTarget = 'before'
  } else if (
    afterRes.value !== undefined &&
    beforeRes.value !== undefined &&
    afterRes.value >= beforeRes.value
  ) {
    errors.modified = '开始日期不能晚于结束日期'
    errors.modifiedTarget = 'after'
  }

  if (errors.exts || errors.size || errors.modified) {
    return { ok: false, errors }
  }

  const next: EntryFilters = {}
  if (extsRes.ok && extsRes.value !== undefined) next.exts = extsRes.value
  if (minRes.ok && minRes.value !== undefined) next.min_size = minRes.value
  if (maxRes.ok && maxRes.value !== undefined) next.max_size = maxRes.value
  if (afterRes.ok && afterRes.value !== undefined) next.modified_after = afterRes.value
  if (beforeRes.ok && beforeRes.value !== undefined) next.modified_before = beforeRes.value
  const hasTags = triStateToBool(draft.hasTags)
  if (hasTags !== undefined) next.has_tags = hasTags
  const hasNote = triStateToBool(draft.hasNote)
  if (hasNote !== undefined) next.has_note = hasNote

  return { ok: true, value: next }
}

export function removeFilterKey(value: EntryFilters, key: FilterKey): EntryFilters {
  const next = { ...value }
  delete next[key]
  return next
}

export function buildActiveFilterChips(value: EntryFilters): ActiveFilterChip[] {
  const chips: ActiveFilterChip[] = []

  if (value.exts !== undefined) {
    const items = value.exts
      .split(/[,，\s]+/)
      .map((s) => s.trim().replace(/^\./, '').toLowerCase())
      .filter(Boolean)
    if (items.length > 0) {
      const preview = items.length <= 3
        ? items.join(', ')
        : `${items.slice(0, 3).join(', ')} +${items.length - 3}`
      chips.push({
        key: 'exts',
        prefix: '扩展名',
        text: preview,
        title: items.length > 3 ? `扩展名：${items.join(', ')}` : undefined,
      })
    }
  }

  if (value.min_size !== undefined) {
    chips.push({
      key: 'min_size',
      prefix: '大小 ≥',
      text: formatFilterBytes(value.min_size),
      title: `${value.min_size.toLocaleString()} 字节`,
    })
  }

  if (value.max_size !== undefined) {
    chips.push({
      key: 'max_size',
      prefix: '大小 ≤',
      text: formatFilterBytes(value.max_size),
      title: `${value.max_size.toLocaleString()} 字节`,
    })
  }

  if (value.modified_after !== undefined) {
    chips.push({ key: 'modified_after', prefix: '修改 ≥', text: dateLabel(value.modified_after, false) })
  }

  if (value.modified_before !== undefined) {
    chips.push({ key: 'modified_before', prefix: '修改 ≤', text: dateLabel(value.modified_before, true) })
  }

  if (value.has_tags !== undefined) {
    chips.push({
      key: 'has_tags',
      prefix: '标签',
      text: value.has_tags ? '有' : '无',
    })
  }

  if (value.has_note !== undefined) {
    chips.push({
      key: 'has_note',
      prefix: '备注',
      text: value.has_note ? '有' : '无',
    })
  }

  return chips
}
