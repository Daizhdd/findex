import type { SyncMode } from './components/MountSyncModeControl'
import type { AgentSummary } from './components/agentTypes'

export interface TagItem {
  auto_rule_count?: number
  id: number
  name: string
  color: string
  count?: number
  source?: string
}

export interface MountItem {
  id: number
  path: string
  name: string
  enabled: boolean
  fold_projects: boolean
  ignore_patterns: string[]
  sync_mode?: SyncMode
  sync_interval_minutes?: number
  last_scanned_at: number | null
  last_scan_attempt_at: number | null
  scan_error: string
  scan_error_count: number
  file_count: number
  project_count: number
  total_size: number
  created_at: number
}

export interface ScanResult {
  mount_id: number
  scanned_files: number
  folded_projects: number
  removed_entries: number
  total_size: number
  duration_ms: number
  partial?: boolean
  error_count?: number
  error?: string
}

export interface EntryItem {
  search_hit?: { scope: string; before: string; match: string; after: string }
  ai_summary?: string
  id: number
  mount_id: number
  mount_name: string
  mount_path: string
  path: string
  rel_path: string
  parent_dir: string
  name: string
  ext: string
  is_project: boolean
  project_type: string
  project_file_count: number
  category: string
  size: number
  mtime: number
  ctime: number
  quick_hash: string
  full_hash: string
  starred: boolean
  note: string
  indexed_at: number
  tags: TagItem[]
}

export interface SmartCollectionRules {
  categories?: string[]
  exts?: string[]
  name_contains?: string
  path_contains?: string
  min_size?: number | null
  max_size?: number | null
  modified_within_days?: number | null
  only_projects?: boolean | null
  only_starred?: boolean | null
  tag_names?: string[]
  has_note?: boolean | null
  has_tags?: boolean | null
}

export interface SmartCollection {
  id: number
  name: string
  icon: string
  description: string
  rules: SmartCollectionRules
  count: number
  created_at: number
}

export interface CategoryStat {
  category: string
  count: number
  size: number
}

export interface OverviewStats {
  total_entries: number
  total_projects: number
  total_files: number
  total_size: number
  starred_count: number
  categories: CategoryStat[]
}

export interface WatcherStatus {
  running: boolean
  watched_mounts: number
  interval_mounts?: number
  manual_mounts?: number
  pending_syncs: number
  events_handled: number
  last_event_at: number | null
  errors?: Record<string, string>
}

export interface ActivityLog {
  id: number
  event_type: string
  message: string
  detail: string
  created_at: number
}

export interface OverviewData {
  agent_summary?: AgentSummary
  stats: OverviewStats
  category_meta: Record<string, { label: string; description: string }>
  mounts: MountItem[]
  collections: SmartCollection[]
  tags: TagItem[]
  watcher: WatcherStatus
  activities: ActivityLog[]
}

export interface OfficePage {
  title: string
  blocks: (
    | { kind: 'heading' | 'paragraph'; text: string }
    | { kind: 'table' | 'sheet'; rows: string[][]; display?: Record<string, string> }
  )[]
}

export interface EntryPreview {
  encoding?: string
  table?: { rows: string[][]; clipped: boolean; delimiter: string }
  kind: 'image' | 'audio' | 'video' | 'pdf' | 'text' | 'office' | 'project' | 'none'
  pages?: OfficePage[]
  url?: string
  content?: string
  truncated?: boolean
  children?: { name: string; is_dir: boolean }[]
  reason?: string
}

export interface ZipPreviewData {
  kind: 'zip'
  members: { path: string; is_dir: boolean; size: number; encrypted: boolean }[]
  file_count: number
  total_size: number
  encrypted_count: number
  truncated: boolean
}

export type FilePreviewData = EntryPreview | ZipPreviewData

export interface DuplicateGroup {
  hash: string
  size: number
  wasted_size: number
  count: number
  items: EntryItem[]
}

export interface HealthCheckupData {
  duplicate_check: { checked_groups: number; truncated: boolean; skipped_files: number }
  duplicate_groups: DuplicateGroup[]
  duplicate_group_count: number
  total_wasted_size: number
  largest_files: EntryItem[]
  protected_projects: EntryItem[]
  protected_project_count: number
}

export type NavSection =
  | { type: 'all' }
  | { type: 'starred' }
  | { type: 'category'; category: string }
  | { type: 'collection'; collectionId: number }
  | { type: 'tag'; tagId: number }
  | { type: 'mount'; mountId: number; folder?: string; folderRecursive?: boolean }
  | { type: 'health' }
  | { type: 'space' }
  | { type: 'versions' }
