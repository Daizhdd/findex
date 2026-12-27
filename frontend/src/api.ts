import type {
  EntryItem,
  FilePreviewData,
  HealthCheckupData,
  MountItem,
  NavSection,
  OverviewData,
  ScanResult,
  SmartCollection,
  TagItem,
} from './types'
import type { EntryFilters } from './components/entryFiltersModel'
import type { IntakeRequest, LocalDiscoveryData, ScanJobStatus } from './components/discoveryTypes'
import type { SyncMode } from './components/MountSyncModeControl'
import type { AgentLogPage, AgentProposal, AgentRevertResult, AgentStatusData } from './components/agentTypes'

// One scope for the list, folder counts, saved searches, selection and exports.
export function entryScope(nav: NavSection, search: string, filters: EntryFilters) {
  return {
    ...filters,
    q: search.trim(),
    category: nav.type === 'category' ? nav.category : undefined,
    collection_id: nav.type === 'collection' ? nav.collectionId : undefined,
    tag_id: nav.type === 'tag' ? nav.tagId : undefined,
    mount_id: nav.type === 'mount' ? nav.mountId : undefined,
    folder: nav.type === 'mount' ? nav.folder ?? '' : undefined,
    folder_recursive: nav.type === 'mount' ? nav.folderRecursive ?? true : undefined,
    starred: nav.type === 'starred' ? true : undefined,
  }
}

export async function request<T>(url: string, init?: RequestInit): Promise<T> {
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

export interface BatchReceipt {
  updated: number
  changed: number
  undo_token: string | null
  undo_seconds: number
}

type CollectionInput = Pick<SmartCollection, 'name' | 'icon' | 'description' | 'rules'>
type EntryPage = { items: EntryItem[]; total: number; limit: number; offset: number }

export const api = {
  getOverview: (signal?: AbortSignal) => request<OverviewData>('/api/overview', { signal }),

  getAgentStatus: () => request<AgentStatusData>('/api/agent/status'),

  listAgentProposals: (status: AgentProposal['status'] | 'all' = 'all', limit = 50) =>
    request<{ items: AgentProposal[]; pending_count: number }>(`/api/agent/proposals?status=${status}&limit=${limit}`),

  applyAgentProposal: (id: number) =>
    request<{
      proposal: AgentProposal
      result: Required<Pick<AgentProposal['applied_result'], 'applied_actions' | 'affected_entries' | 'created_collections' | 'created_tags'>>
    }>(`/api/agent/proposals/${id}/apply`, { method: 'POST' }),

  rejectAgentProposal: (id: number, reason?: string) =>
    request<{ proposal: AgentProposal }>(`/api/agent/proposals/${id}/reject`, {
      method: 'POST', body: JSON.stringify({ reason }),
    }),

  revertAgentProposal: (id: number) =>
    request<AgentRevertResult>(`/api/agent/proposals/${id}/revert`, { method: 'POST' }),

  listAgentLogs: (limit = 50) => request<AgentLogPage>(`/api/agent/logs?limit=${limit}`),

  listEntries: (
    params: Record<string, string | number | boolean | undefined | null>,
    signal?: AbortSignal,
  ) => {
    const qs = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        qs.set(k, String(v))
      }
    })
    // Keep long searches and Explorer path lists out of request URLs.
    if (/^(?:"|(?:正文|备注|摘要|标签|文件名)[:：])/.test(qs.get('q') ?? '') || qs.toString().length > 1800) {
      return request<EntryPage>('/api/entries/search', {
        method: 'POST', body: JSON.stringify(params), signal,
      })
    }
    return request<EntryPage>(`/api/entries?${qs}`, { signal })
  },

  getEntry: (id: number) => request<EntryItem>(`/api/entries/${id}`),
  getEntryPreview: (id: number, signal?: AbortSignal) =>
    request<FilePreviewData>(`/api/entries/${id}/preview`, { signal }),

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

  batchStar: (entry_ids: number[], starred: boolean) =>
    request<BatchReceipt>('/api/entries/batch/star', {
      method: 'POST',
      body: JSON.stringify({ entry_ids, starred, with_undo: true }),
    }),

  batchTags: (entry_ids: number[], tag_ids: number[], mode: 'add' | 'remove' | 'replace') =>
    request<BatchReceipt>('/api/entries/batch/tags', {
      method: 'POST',
      body: JSON.stringify({ entry_ids, tag_ids, mode, with_undo: true }),
    }),

  undoBatch: (token: string) =>
    request<{ restored: number; skipped: number }>('/api/entries/batch/undo', {
      method: 'POST',
      body: JSON.stringify({ token }),
    }),

  createMount: (body: {
    path: string
    name?: string
    fold_projects?: boolean
    ignore_patterns?: string[]
    sync_mode?: SyncMode
    sync_interval_minutes?: number
  }) =>
    request<{ mount: MountItem; scan: ScanResult | null }>('/api/mounts', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  updateMount: (
    id: number,
    body: {
      name?: string
      enabled?: boolean
      fold_projects?: boolean
      ignore_patterns?: string[]
      sync_mode?: SyncMode
      sync_interval_minutes?: number
    },
  ) =>
    request<MountItem>(`/api/mounts/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  deleteMount: (id: number) => request<{ ok: boolean }>(`/api/mounts/${id}`, { method: 'DELETE' }),

  scanMount: (id: number) =>
    request<ScanResult>(`/api/mounts/${id}/scan`, { method: 'POST' }),

  scanAll: () => request<{ results: (ScanResult | { mount_id: number; error: string })[] }>('/api/scan-all', { method: 'POST' }),

  getLocalDiscovery: () => request<LocalDiscoveryData>('/api/discovery/local'),

  startDiscoveryIntake: (body: IntakeRequest) =>
    request<ScanJobStatus>('/api/discovery/intake', {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  getCurrentScanJob: () => request<{ job: ScanJobStatus | null }>('/api/scan-jobs/current'),

  cancelScanJob: (jobId: string) =>
    request<ScanJobStatus>(`/api/scan-jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: 'POST',
    }),

  createTag: (name: string, color: string) =>
    request<TagItem>('/api/tags', { method: 'POST', body: JSON.stringify({ name, color }) }),

  deleteTag: (id: number) => request<{ ok: boolean }>(`/api/tags/${id}`, { method: 'DELETE' }),

  createCollection: (body: CollectionInput) =>
    request<SmartCollection>('/api/collections', {
      method: 'POST', body: JSON.stringify(body),
    }),

  updateCollection: (id: number, body: CollectionInput) =>
    request<SmartCollection>(`/api/collections/${id}`, {
      method: 'PATCH', body: JSON.stringify(body),
    }),

  previewCollection: (rules: SmartCollection['rules'], signal: AbortSignal) =>
    request<{ total: number; sample: EntryItem[] }>('/api/collections/preview', {
      method: 'POST', body: JSON.stringify({ name: '预览', rules }), signal,
    }),

  deleteCollection: (id: number) =>
    request<{ ok: boolean }>(`/api/collections/${id}`, { method: 'DELETE' }),

  getHealthCheckup: (full = false, signal?: AbortSignal) =>
    request<HealthCheckupData>(full ? '/api/health-checkup?full=true' : '/api/health-checkup', { signal }),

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

  exportMirror: (body: Partial<ReturnType<typeof entryScope>> & {
    target_dir: string
    mode: 'shortcut' | 'hardlink'
    group_by: 'category' | 'flat' | 'tag'
    entry_ids?: number[] | null
    preview?: boolean
    preview_token?: string
    clean_previous?: boolean
  }) =>
    request<{
      target_dir: string
      matched: number
      planned: number
      preserved: number
      to_clean: number
      preview: boolean
      preview_token: string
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
