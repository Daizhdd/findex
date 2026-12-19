import type { OfficePage } from '../types'

export interface OfficeHit {
  page: number
  block: number
  row?: number
  column?: number
  start: number
  end: number
}

export function findOfficeText(pages: OfficePage[], query: string): OfficeHit[] {
  if (!query.trim()) return []
  const hits: OfficeHit[] = []
  const pattern = new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'giu')
  function scan(text: string, page: number, block: number, row?: number, column?: number) {
    for (const { index, 0: match } of text.matchAll(pattern)) {
      hits.push({ page, block, row, column, start: index, end: index + match.length })
    }
  }
  pages.forEach(({ blocks }, p) => blocks.forEach((block, b) => {
    if ('text' in block) scan(block.text, p, b)
    else block.rows.forEach((row, r) => row.forEach((cell, c) => {
      if (block.kind !== 'sheet' || c > 0) scan(cell, p, b, r, c)
    }))
  }))
  return hits
}
