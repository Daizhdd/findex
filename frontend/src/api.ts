import type {
  EntryItem,
  EntryPreview,
  HealthCheckupData,
  MountItem,
  OverviewData,
  SmartCollection,
  SmartCollectionRules,
  TagItem,
} from './types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  })
  if (!res.ok) {
    let detail = `请求失败 (${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
    } catch {
      // ignore
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  getOverview: () => request<OverviewData>('/api/overview'),

  listEntries: (params: Record<string, string | number | boolean | undefined | null>) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v))
      }
    })
    return request<{ items: EntryItem[]; total: number; limit: number; offset: number }>(
      `/api/entries?${qs.toString()}`,
    )
  },

  getEntry: (id: number) => request<EntryItem>(`/api/entries/${id}`),
  getEntryPreview: (id: number) => request<EntryPreview>(`/api/entries/${id}/preview`),

  updateEntry: (id: number, body: { starred?: boolean; note?: string }) =>
    request<EntryItem>(`/api/entries/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  setEntryTags: (id: number, tag_ids: number[]) =>
    request<EntryItem>(`/api/entries/${id}/tags`, {
      method: 'PUT',
      body: JSON.stringify({ tag_ids }),
    }),

  createMount: (body: {
    path: string
    name?: string
    fold_projects?: boolean
    ignore_patterns?: string[]
  }) =>
    request<{ mount: MountItem; scan: unknown }>('/api/mounts', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  updateMount: (
    id: number,
    body: { name?: string; enabled?: boolean; fold_projects?: boolean; ignore_patterns?: string[] },
  ) =>
    request<MountItem>(`/api/mounts/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  deleteMount: (id: number) => request<{ ok: boolean }>(`/api/mounts/${id}`, { method: 'DELETE' }),

  scanMount: (id: number) =>
    request<{
      mount_id: number
      scanned_files: number
      folded_projects: number
      removed_entries: number
      total_size: number
      duration_ms: number
    }>(`/api/mounts/${id}/scan`, { method: 'POST' }),

  scanAll: () => request<{ results: unknown[] }>('/api/scan-all', { method: 'POST' }),

  createTag: (name: string, color: string) =>
    request<TagItem>('/api/tags', { method: 'POST', body: JSON.stringify({ name, color }) }),

  deleteTag: (id: number) => request<{ ok: boolean }>(`/api/tags/${id}`, { method: 'DELETE' }),

  createCollection: (body: {
    name: string
    icon: string
    description: string
    rules: SmartCollectionRules
  }) =>
    request<SmartCollection>('/api/collections', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  previewCollection: (body: {
    name: string
    icon: string
    description: string
    rules: SmartCollectionRules
  }) =>
    request<{ total: number; sample: EntryItem[] }>('/api/collections/preview', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  deleteCollection: (id: number) =>
    request<{ ok: boolean }>(`/api/collections/${id}`, { method: 'DELETE' }),

  getHealthCheckup: () => request<HealthCheckupData>('/api/health-checkup'),

  getQuickDirs: () => request<{ label: string; path: string }[]>('/api/system/quick-dirs'),

  browseDirs: (path = '') => {
    const qs = path ? `?path=${encodeURIComponent(path)}` : ''
    return request<{
      current: string
      parent: string
      breadcrumbs: { name: string; path: string }[]
      dirs: { name: string; path: string; is_drive: boolean }[]
      quick_dirs: { label: string; path: string }[]
    }>(`/api/system/browse-dirs${qs}`)
  },

  pickDirectory: (title?: string, initial_dir?: string) =>
    request<{ cancelled: boolean; path: string }>('/api/actions/pick-directory', {
      method: 'POST',
      body: JSON.stringify({ title: title || '选择文件夹', initial_dir: initial_dir || '' }),
    }),

  openEntry: (entry_id: number) =>
    request<{ ok: boolean }>('/api/actions/open', {
      method: 'POST',
      body: JSON.stringify({ entry_id }),
    }),

  revealEntry: (entry_id: number) =>
    request<{ ok: boolean }>('/api/actions/reveal', {
      method: 'POST',
      body: JSON.stringify({ entry_id }),
    }),

  exportMirror: (body: {
    target_dir: string
    mode: 'shortcut' | 'hardlink'
    group_by: 'category' | 'flat' | 'tag'
    collection_id?: number | null
    category?: string | null
    mount_id?: number | null
    clean_previous?: boolean
  }) =>
    request<{
      target_dir: string
      hardlinks_created: number
      shortcuts_created: number
      cleaned_previous: number
      skipped: number
      total_exported: number
    }>('/api/actions/export-mirror', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
}
