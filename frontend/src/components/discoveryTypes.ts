import type { SyncMode } from './MountSyncModeControl'

export type DiscoverySourceKind = 'user_folder' | 'data_drive'
export type DiscoverySourceStatus = 'ready' | 'mounted' | 'covered' | 'contains_mounted'

export interface DiscoverySource {
  id: string
  label: string
  path: string
  kind: DiscoverySourceKind
  status: DiscoverySourceStatus
  recommended: boolean
  hint: string
  conflict_mount_names: string[]
  total_bytes?: number | null
  free_bytes?: number | null
}

export interface LocalDiscoveryData {
  sources: DiscoverySource[]
  default_drive_ignores: string[]
  active_job: ScanJobStatus | null
}

export interface IntakeItemInput {
  path: string
  name?: string
  kind?: DiscoverySourceKind
  fold_projects?: boolean
  ignore_patterns?: string[]
  sync_mode?: SyncMode
  sync_interval_minutes?: number
}

export interface IntakeRequest {
  items: IntakeItemInput[]
  fold_projects: boolean
  use_drive_noise_filter: boolean
  drive_sync_mode?: SyncMode
  drive_sync_interval_minutes?: number
}

export type ScanJobState = 'running' | 'completed' | 'cancelled' | 'failed'

export interface ScanJobMountSummary {
  mount_id: number
  name: string
  path: string
  status: 'pending' | 'scanning' | 'completed' | 'cancelled' | 'failed'
  scanned_files: number
  folded_projects: number
  error?: string
}

export interface ScanJobStatus {
  job_id: string
  status: ScanJobState
  total_mounts: number
  completed_mounts: number
  current_mount_id: number | null
  current_mount_name: string
  current_dir: string
  scanned_files: number
  folded_projects: number
  total_size: number
  error_count: number
  created_count: number
  skipped: { path: string; reason: string }[]
  mounts: ScanJobMountSummary[]
  started_at: number
  finished_at: number | null
}
