import type { entryScope } from '../api'
import type { NavSection, OverviewData } from '../types'
import type { EntryFilters } from './entryFiltersModel'

export type SearchState = {
  nav: NavSection; search: string; filters: EntryFilters
  sortBy: 'name' | 'mtime' | 'size'; sortDir: 'asc' | 'desc'
}
type Params = ReturnType<typeof entryScope> & { sort_by: SearchState['sortBy']; sort_dir: SearchState['sortDir'] }
export type Saved = { id: number; name: string; params: Params }

export function unpack(p: Params): SearchState {
  const { q, category, mount_id, tag_id, collection_id, starred, sort_by, sort_dir, ...filters } = p
  const nav: NavSection = mount_id ? { type:'mount', mountId:mount_id } : collection_id ? {type:'collection', collectionId:collection_id}
    : tag_id ? {type:'tag', tagId:tag_id} : category ? {type:'category', category} : starred ? {type:'starred'} : {type:'all'}
  return { nav, search:q, filters, sortBy:sort_by, sortDir:sort_dir }
}

export function scopeLabel(nav: NavSection, data: OverviewData) {
  if (nav.type === 'mount') return data.mounts.find(m=>m.id===nav.mountId)?.name
  if (nav.type === 'collection') return data.collections.find(m=>m.id===nav.collectionId)?.name
  if (nav.type === 'tag') return data.tags.find(m=>m.id===nav.tagId)?.name
  if (nav.type === 'category') return data.category_meta[nav.category]?.label ?? nav.category
  return nav.type === 'starred' ? '星标收藏' : '全部档案'
}
