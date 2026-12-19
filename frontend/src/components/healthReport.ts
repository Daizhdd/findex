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

const normalizePath = (path: string) => path.replace(/\\/g, '/').toLowerCase()

export function searchGroups(groups: DuplicateGroup[], query: string, sort: string): GroupMatch[] {
  const term = normalizePath(query.trim().replace(/^"(.+)"$/, '$1'))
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

// A quoted field alone does not prevent spreadsheet apps from evaluating it.
function csvField(value: string | number) {
  const raw = String(value)
  const guard = /^[\s\p{Cc}\p{Cf}]*[=+\-@]/u.test(raw.normalize('NFKC')) || /^[\t\r\n]/.test(raw)
  return '"' + (guard ? "'" : '') + raw.replace(/"/g, '""') + '"'
}

export function downloadReport(matches: GroupMatch[], scope: ReportScope) {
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
  const blob = new Blob(['\uFEFF', rows.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = '拾序-重复文件-' + date.replace(/[: ]/g, '-') + '.csv'
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 10000)
}
