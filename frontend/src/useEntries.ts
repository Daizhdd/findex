import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from './api'
import type { EntryItem, NavSection } from './types'

const PAGE_SIZE = 200
const EMPTY: EntryItem[] = []

interface Page {
  loadId: number
  queryKey: string
  revision: string
  items: EntryItem[]
  total: number
}

// A watcher refresh replaces the visible range. Loading more only fetches
// the next page, unless the index changed while the request was in flight.
export function useEntries(
  nav: NavSection,
  search: string,
  sortBy: string,
  sortDir: string,
  indexVersion: string | null,
) {
  const params = useMemo(() => {
    const query: Record<string, string | number | boolean> = {
      q: search.trim(), sort_by: sortBy, sort_dir: sortDir,
    }
    if (nav.type === 'category') query.category = nav.category
    if (nav.type === 'collection') query.collection_id = nav.collectionId
    if (nav.type === 'tag') query.tag_id = nav.tagId
    if (nav.type === 'mount') query.mount_id = nav.mountId
    if (nav.type === 'starred') query.starred = true
    return query
  }, [nav, search, sortBy, sortDir])
  const queryKey = JSON.stringify(params)
  const enabled = nav.type !== 'health' && indexVersion !== null
  const [refreshId, setRefreshId] = useState(0)
  const revision = JSON.stringify([indexVersion, refreshId])
  const [page, setPage] = useState<Page | null>(null)
  const previous = useRef<Page | null>(null)
  const [loadId, setLoadId] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const refresh = useCallback(() => setRefreshId((i) => i + 1), [])
  const loadMore = useCallback(() => setLoadId((i) => i + 1), [])

  useEffect(() => {
    setError('')
    if (!enabled) {
      previous.current = null
      setPage(null)
      setLoading(false)
      return
    }
    const controller = new AbortController()
    const { signal } = controller
    const old = previous.current?.queryKey === queryKey ? previous.current : null
    setLoading(true)

    async function load() {
      // If the index changed between page requests, restart from offset
      // zero rather than duplicating a row or silently skipping one.
      const append = old && loadId !== old.loadId && old.revision === revision
      const goal = append ? old.items.length + PAGE_SIZE : Math.max(PAGE_SIZE, old?.items.length ?? 0)
      let items = append ? [...old.items] : []
      let total = append ? old.total : 0
      const seen = new Set(items.map((item) => item.id))
      let restarted = false
      while (items.length < goal) {
        const { items: chunk, total: count } = await api.listEntries({
          ...params, limit: Math.min(500, goal - items.length), offset: items.length,
        }, signal)
        if (signal.aborted) return
        if (items.length && (count !== total || chunk.some((row) => seen.has(row.id)))) {
          if (restarted) throw new Error('索引正在变化，请稍后重试')
          restarted = true
          seen.clear()
          items = []
          continue
        }
        total = count
        chunk.forEach((row) => seen.add(row.id))
        items.push(...chunk)
        if (!chunk.length || items.length >= total) break
      }
      const next = { loadId, queryKey, revision, items, total }
      previous.current = next
      setPage(next)
    }

    load()
      .catch((err) => {
        if (!signal.aborted) setError(err instanceof Error ? err.message : '加载文件列表失败')
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [enabled, queryKey, params, revision, loadId])

  const current = enabled && page?.queryKey === queryKey ? page : null
  return {
    entries: current?.items ?? EMPTY,
    totalEntries: current?.total ?? 0,
    loadingEntries: loading || (enabled && !current && !error),
    listError: error,
    queryKey,
    refresh,
    loadMore,
  }
}
