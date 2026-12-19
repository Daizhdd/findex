import type { SmartCollectionRules } from '../types'

export type TriState = 'any' | 'yes' | 'no'

export type ExtendedSmartCollectionRules = SmartCollectionRules & {
  has_note?: boolean | null
  has_tags?: boolean | null
}

export const BYTES_PER_MB = 1024 * 1024
export const MAX_EXT_COUNT = 32
export const MAX_EXT_LENGTH = 32
const MAX_TAG_COUNT = 200
const MAX_DAYS = 100_000_000
const VALID_EXT_RE = /^[^.\s,，/\\:*?"<>|\x00-\x1f\x7f]{1,32}$/

export interface RulesDraft {
  categories: string[]
  extsText: string
  extsTouched: boolean
  nameContains: string
  pathContains: string
  minSizeText: string
  minSizeTouched: boolean
  maxSizeText: string
  maxSizeTouched: boolean
  daysText: string
  onlyProjects: TriState
  onlyStarred: boolean
  onlyStarredTouched: boolean
  tagNames: string[]
  hasNote: TriState
  hasTags: TriState
}

export interface RuleFieldErrors {
  exts?: string
  minSize?: string
  maxSize?: string
  sizeRange?: string
  days?: string
  tags?: string
}

export interface RulesEvaluation {
  rules: SmartCollectionRules
  error: string
  fieldErrors: RuleFieldErrors
}

function boolToTri(value: boolean | null | undefined): TriState {
  if (value === true) return 'yes'
  if (value === false) return 'no'
  return 'any'
}

function triToBool(state: TriState): boolean | null {
  if (state === 'yes') return true
  if (state === 'no') return false
  return null
}

function uniqueStrings(items: string[] | undefined): string[] {
  if (!items?.length) return []
  const out: string[] = []
  const seen = new Set<string>()
  for (const item of items) {
    const trimmed = item?.trim()
    if (!trimmed || seen.has(trimmed)) continue
    seen.add(trimmed)
    out.push(trimmed)
  }
  return out
}

export function formatBytesAsMb(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return ''
  if (bytes === 0) return '0'
  if (bytes < 0) return String(bytes / BYTES_PER_MB)
  const mb = bytes / BYTES_PER_MB
  for (let d = 0; d <= 4; d++) {
    const rounded = Number(mb.toFixed(d))
    if (Math.round(rounded * BYTES_PER_MB) === bytes) return String(rounded)
  }
  if (mb >= 0.01) return String(Number(mb.toFixed(4)))
  const exp = Math.floor(Math.log10(mb))
  const decimals = Math.min(10, Math.max(4, -exp + 2))
  return mb.toFixed(decimals).replace(/\.?0+$/, '')
}

export function isExactMbText(bytes: number | null | undefined, text: string): boolean {
  if (bytes === null || bytes === undefined) return true
  const num = Number(text)
  return Number.isFinite(num) && Math.round(num * BYTES_PER_MB) === bytes
}

export function createRulesDraft(initial: SmartCollectionRules): RulesDraft {
  const src = initial as ExtendedSmartCollectionRules
  return {
    categories: uniqueStrings(src.categories),
    extsText: (src.exts ?? []).filter(Boolean).join(', '),
    extsTouched: false,
    nameContains: src.name_contains ?? '',
    pathContains: src.path_contains ?? '',
    minSizeText: formatBytesAsMb(src.min_size),
    minSizeTouched: false,
    maxSizeText: formatBytesAsMb(src.max_size),
    maxSizeTouched: false,
    daysText:
      src.modified_within_days !== null && src.modified_within_days !== undefined
        ? String(src.modified_within_days)
        : '',
    onlyProjects: boolToTri(src.only_projects),
    onlyStarred: src.only_starred === true,
    onlyStarredTouched: false,
    tagNames: uniqueStrings(src.tag_names),
    hasNote: boolToTri(src.has_note),
    hasTags: boolToTri(src.has_tags),
  }
}

export function hasAdvancedRules(initial: SmartCollectionRules): boolean {
  const src = initial as ExtendedSmartCollectionRules
  return Boolean(
    (src.path_contains ?? '').trim() ||
    uniqueStrings(src.tag_names).length > 0 ||
    src.has_note !== null && src.has_note !== undefined ||
    src.has_tags !== null && src.has_tags !== undefined,
  )
}

export function countAdvancedRules(draft: RulesDraft): number {
  let count = 0
  if (draft.pathContains.trim()) count++
  if (draft.tagNames.length > 0) count++
  if (draft.hasTags !== 'any') count++
  if (draft.hasNote !== 'any') count++
  return count
}

export function parseExtensions(
  raw: string,
): { ok: true; value: string[] } | { ok: false; error: string } {
  const trimmed = raw.trim()
  if (!trimmed) return { ok: true, value: [] }
  const tokens = trimmed.split(/[,，\s]+/).filter(Boolean)
  if (!tokens.length) return { ok: true, value: [] }

  const unique: string[] = []
  const seen = new Set<string>()
  for (const token of tokens) {
    const normalized = (token.startsWith('.') ? token.slice(1) : token).toLowerCase()
    if (!normalized) {
      return { ok: false, error: `扩展名「${token}」无效` }
    }
    if (normalized.length > MAX_EXT_LENGTH) {
      return { ok: false, error: `扩展名「${token}」不能超过 ${MAX_EXT_LENGTH} 个字符` }
    }
    if (!VALID_EXT_RE.test(normalized)) {
      return { ok: false, error: `扩展名「${token}」不能包含路径符号或额外点` }
    }
    if (!seen.has(normalized)) {
      seen.add(normalized)
      unique.push(`.${normalized}`)
    }
  }
  if (unique.length > MAX_EXT_COUNT) {
    return { ok: false, error: `扩展名最多 ${MAX_EXT_COUNT} 个（当前 ${unique.length} 个）` }
  }
  return { ok: true, value: unique }
}

function parseMbToBytes(
  text: string,
  touched: boolean,
  original: number | null | undefined,
  label: string,
): { ok: true; value: number | null } | { ok: false; error: string } {
  if (!touched) {
    if (original === null || original === undefined) return { ok: true, value: null }
    if (!Number.isSafeInteger(original) || original < 0) {
      return { ok: false, error: `${label}必须为非负字节数` }
    }
    return { ok: true, value: original }
  }
  const trimmed = text.trim()
  if (!trimmed) return { ok: true, value: null }
  if (!/^\d+(?:\.\d+)?$/.test(trimmed)) {
    return { ok: false, error: `${label}请输入非负数字` }
  }
  const num = Number(trimmed)
  const rawBytes = num * BYTES_PER_MB
  const bytes = Math.round(rawBytes)
  if (!Number.isFinite(num) || num < 0 || !Number.isSafeInteger(bytes) || rawBytes > Number.MAX_SAFE_INTEGER) {
    return { ok: false, error: `${label}超出支持范围` }
  }
  return { ok: true, value: bytes }
}

function parsePositiveDays(
  text: string,
): { ok: true; value: number | null } | { ok: false; error: string } {
  const trimmed = text.trim()
  if (!trimmed) return { ok: true, value: null }
  if (!/^\d+$/.test(trimmed)) {
    return { ok: false, error: '最近修改天数请输入正整数' }
  }
  const days = Number(trimmed)
  if (!Number.isSafeInteger(days) || days < 1) {
    return { ok: false, error: '最近修改天数请输入正整数' }
  }
  if (days > MAX_DAYS) {
    return { ok: false, error: '最近修改天数超出支持范围' }
  }
  return { ok: true, value: days }
}

export function evaluateRulesDraft(
  draft: RulesDraft,
  base: SmartCollectionRules,
): RulesEvaluation {
  const fieldErrors: RuleFieldErrors = {}
  const baseExt = base as ExtendedSmartCollectionRules

  let exts = baseExt.exts ?? []
  if (draft.extsTouched) {
    const res = parseExtensions(draft.extsText)
    if (res.ok) exts = res.value
    else fieldErrors.exts = res.error
  }

  const minRes = parseMbToBytes(draft.minSizeText, draft.minSizeTouched, baseExt.min_size, '最小体积')
  if (!minRes.ok) fieldErrors.minSize = minRes.error

  const maxRes = parseMbToBytes(draft.maxSizeText, draft.maxSizeTouched, baseExt.max_size, '最大体积')
  if (!maxRes.ok) fieldErrors.maxSize = maxRes.error

  const minSize = minRes.ok ? minRes.value : (baseExt.min_size ?? null)
  const maxSize = maxRes.ok ? maxRes.value : (baseExt.max_size ?? null)
  if (minRes.ok && maxRes.ok && minSize !== null && maxSize !== null && minSize > maxSize) {
    fieldErrors.sizeRange = '最小体积不能大于最大体积'
  }

  const daysRes = parsePositiveDays(draft.daysText)
  if (!daysRes.ok) fieldErrors.days = daysRes.error

  if (draft.hasTags === 'no' && draft.tagNames.length > 0) {
    fieldErrors.tags = '「无标签」不能与指定标签同时生效'
  } else if (draft.tagNames.length > MAX_TAG_COUNT) {
    fieldErrors.tags = `限定标签最多 ${MAX_TAG_COUNT} 个`
  }

  const next: ExtendedSmartCollectionRules = {
    ...baseExt,
    categories: draft.categories,
    exts,
    name_contains: draft.nameContains.trim(),
    path_contains: draft.pathContains.trim(),
    min_size: minSize,
    max_size: maxSize,
    modified_within_days: daysRes.ok ? daysRes.value : (baseExt.modified_within_days ?? null),
    only_projects: triToBool(draft.onlyProjects),
    only_starred: draft.onlyStarred
      ? true
      : draft.onlyStarredTouched
        ? null
        : (baseExt.only_starred ?? null),
    tag_names: draft.tagNames,
    has_note: triToBool(draft.hasNote),
    has_tags: triToBool(draft.hasTags),
  }

  const error =
    fieldErrors.exts ??
    fieldErrors.minSize ??
    fieldErrors.maxSize ??
    fieldErrors.sizeRange ??
    fieldErrors.days ??
    fieldErrors.tags ??
    ''

  return { rules: next, error, fieldErrors }
}
