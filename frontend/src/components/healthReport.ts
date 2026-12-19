import type { DuplicateGroup, EntryItem, HealthCheckupData } from '../types'
import { formatDateTime } from '../utils'

export interface ReportScope {
  coverage: HealthCheckupData['duplicate_check']
  completedAt: number
  stale: boolean
}

export interface GroupMatch {
  group: DuplicateGroup
  files: EntryItem[]
}

export interface HighlightSegment {
  text: string
  match: boolean
}

const normalizePath = (path: string) => path.replace(/\\/g, '/').toLowerCase()

export function normalizeSearchTerm(query: string): string {
  const trimmed = query.trim()
  const unwrapped = /^"[^"]*"$/.test(trimmed) ? trimmed.slice(1, -1).trim() : trimmed
  return normalizePath(unwrapped)
}

export function searchGroups(groups: DuplicateGroup[], query: string, sort: string): GroupMatch[] {
  const term = normalizeSearchTerm(query)
  const matches: GroupMatch[] = []
  for (const group of groups) {
    const files = term
      ? group.items.filter(item => normalizePath(item.path).includes(term))
      : group.items
    if (files.length) matches.push({ group, files })
  }
  const key = sort === 'count' || sort === 'size' ? sort : 'wasted_size'
  return matches.sort(({ group: a }, { group: b }) => b[key] - a[key] || b.wasted_size - a.wasted_size)
}

export function getOtherGroupFiles(match: GroupMatch): EntryItem[] {
  if (match.files.length >= match.group.items.length) return []
  const matchedIds = new Set(match.files.map(item => item.id))
  return match.group.items.filter(item => !matchedIds.has(item.id))
}

export function splitPathHighlight(text: string, term: string): HighlightSegment[] {
  if (!term || !text) return [{ text, match: false }]
  const normalized = normalizePath(text)
  if (normalized.length !== text.length) return [{ text, match: false }]

  const segments: HighlightSegment[] = []
  let cursor = 0
  let index = normalized.indexOf(term, cursor)
  if (index === -1) return [{ text, match: false }]

  while (index !== -1) {
    if (index > cursor) {
      segments.push({ text: text.slice(cursor, index), match: false })
    }
    const end = index + term.length
    segments.push({ text: text.slice(index, end), match: true })
    cursor = end
    index = normalized.indexOf(term, cursor)
  }
  if (cursor < text.length) {
    segments.push({ text: text.slice(cursor), match: false })
  }
  return segments
}

export function formatMatchedPaths(matches: GroupMatch[]): string {
  return matches.flatMap(match => match.files.map(item => `"${item.path}"`)).join('\r\n')
}

// A quoted field alone does not prevent spreadsheet apps from evaluating it.
function csvField(value: string | number) {
  const raw = String(value)
  const guard = /^[\s\p{Cc}\p{Cf}]*[=+\-@]/u.test(raw.normalize('NFKC')) || /^[\t\r\n]/.test(raw)
  return '"' + (guard ? "'" : '') + raw.replace(/"/g, '""') + '"'
}

export function buildReportCsv(matches: GroupMatch[], scope: ReportScope): string {
  const { coverage, stale, completedAt } = scope
  const status = [
    coverage.truncated ? '部分候选' : '全部候选',
    '已检查 ' + coverage.checked_groups + ' 组',
    '跳过 ' + coverage.skipped_files + ' 个文件',
    stale ? '索引已更新' : '',
  ].filter(Boolean).join('，')
  const rows = ['组号,文件名,完整路径,字节数,修改时间,组内总份数,清单内份数,整组潜在冗余字节数（每组仅首行）,SHA-256,体检时间,核验范围']
  const date = formatDateTime(completedAt)
  matches.forEach(({ group, files }, i) => {
    files.forEach((file, j) => {
      rows.push([
        i + 1, file.name, file.path, file.size, formatDateTime(file.mtime),
        group.count, files.length, j === 0 ? group.wasted_size : '', group.hash, date, status,
      ].map(csvField).join(','))
    })
  })
  return rows.join('\r\n')
}

export function downloadReport(matches: GroupMatch[], scope: ReportScope) {
  const date = formatDateTime(scope.completedAt)
  const csv = buildReportCsv(matches, scope)
  const blob = new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = '拾序-重复文件-' + date.replace(/[: ]/g, '-') + '.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10000)
}
