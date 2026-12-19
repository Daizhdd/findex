import { AlertTriangle, CheckCircle2, Loader2, X, XCircle } from 'lucide-react'
import { formatBytes } from '../utils'
import type { ScanJobStatus } from './discoveryTypes'

export interface ScanJobBannerProps {
  job: ScanJobStatus
  cancelling?: boolean
  onCancel: (jobId: string) => void
  onDismiss: () => void
}

export function ScanJobBanner({
  job,
  cancelling = false,
  onCancel,
  onDismiss,
}: ScanJobBannerProps) {
  const totalMounts = Math.max(1, job.total_mounts)
  const completedMounts = Math.max(0, job.completed_mounts)
  const baseProgress = Math.min(100, Math.round((completedMounts / totalMounts) * 100))

  if (job.status === 'running') {
    const isFinalizing = completedMounts >= job.total_mounts && job.total_mounts > 0
    const displayIndex = Math.min(completedMounts + 1, totalMounts)
    const headline = isFinalizing
      ? '正在收尾保存索引'
      : `正在后台收纳「${job.current_mount_name || '目录'}」(${displayIndex}/${totalMounts})`

    return (
      <section
        aria-label="后台扫描进度"
        className="w-full overflow-hidden border-b border-[var(--border-subtle)] bg-[var(--accent-soft)] px-[var(--gutter)] py-2 text-[12.5px] text-[var(--ink-primary)]"
      >
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-3 gap-y-1.5">
          <div className="flex min-w-0 flex-1 items-start gap-2">
            <Loader2
              size={15}
              className="mt-0.5 shrink-0 animate-spin text-[var(--accent)] motion-reduce:animate-none"
            />
            <div className="min-w-0 flex-1 space-y-0.5">
              <div className="flex min-w-0 flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
                <span role="status" className="font-medium text-[var(--ink-primary)]">
                  {headline}
                </span>
                <span className="text-[11.5px] text-[var(--ink-secondary)] font-mono-num">
                  已扫描 {job.scanned_files.toLocaleString()} 个文件 ·{' '}
                  {job.folded_projects.toLocaleString()} 个工程 ·{' '}
                  {formatBytes(job.total_size)}
                </span>
              </div>
              {job.current_dir && (
                <div
                  className="truncate text-[11px] text-[var(--ink-muted)] font-mono-num"
                  title={job.current_dir}
                >
                  {job.current_dir}
                </div>
              )}
            </div>
          </div>

          <button
            type="button"
            disabled={cancelling}
            onClick={() => onCancel(job.job_id)}
            className="inline-flex h-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 text-[12px] font-medium whitespace-nowrap text-[var(--ink-primary)] hover:bg-[var(--bg-hover)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {cancelling ? '正在取消…' : '取消扫描'}
          </button>
        </div>

        <div
          className="relative mt-1.5 h-1 w-full overflow-hidden rounded-full bg-[var(--border-subtle)]"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={baseProgress}
          aria-label="后台收纳进度"
        >
          <div
            className="h-full rounded-full bg-[var(--accent)] transition-[width] duration-300 ease-out"
            style={{ width: `${baseProgress}%` }}
          />
          {baseProgress < 100 && (
            <div
              className="absolute inset-y-0 rounded-full bg-[var(--accent)] opacity-35 animate-pulse motion-reduce:animate-none"
              style={{
                left: `${baseProgress}%`,
                width: `${Math.min(100 - baseProgress, Math.max(12, Math.round(100 / totalMounts)))}%`,
              }}
            />
          )}
        </div>
      </section>
    )
  }

  const hasErrors = job.error_count > 0
  const isCompleted = job.status === 'completed'
  const isCancelled = job.status === 'cancelled'
  const isFailed = job.status === 'failed'

  const toneClass = isFailed
    ? 'bg-[var(--crimson-soft)] text-[var(--crimson)]'
    : isCancelled || hasErrors
      ? 'bg-[var(--amber-soft)] text-[var(--amber)]'
      : 'bg-[var(--forest-soft)] text-[var(--forest)]'

  const Icon = isFailed ? XCircle : isCancelled || hasErrors ? AlertTriangle : CheckCircle2

  let summary = ''
  if (isCompleted) {
    const extras: string[] = []
    if (job.error_count > 0) {
      extras.push(`跳过 ${job.error_count.toLocaleString()} 个无权限/异常项`)
    }
    if (job.skipped.length > 0) {
      extras.push(`忽略 ${job.skipped.length.toLocaleString()} 个重叠目录`)
    }
    summary = `本机收纳完成：共索引 ${job.scanned_files.toLocaleString()} 个文件、${job.folded_projects.toLocaleString()} 个工程`
    if (extras.length > 0) {
      summary += `（${extras.join('，')}）`
    }
  } else if (isCancelled) {
    summary = '已取消扫描（已完成的目录索引已保留）'
  } else {
    const firstError = job.mounts.find((m) => m.error)?.error
    summary = `后台收纳失败：已完成 ${completedMounts}/${totalMounts} 个目录`
    if (firstError) {
      summary += `（${firstError}）`
    } else if (job.error_count > 0) {
      summary += `（${job.error_count.toLocaleString()} 个异常项）`
    }
  }

  return (
    <section
      aria-label="后台扫描结果"
      className={`flex w-full min-w-0 items-center gap-2 border-b border-[var(--border-subtle)] px-[var(--gutter)] py-1.5 text-[12.5px] ${toneClass}`}
    >
      <Icon size={15} className="shrink-0" />
      <span role="status" className="min-w-0 flex-1 break-words">
        {summary}
      </span>
      <button
        type="button"
        aria-label="关闭扫描进度提示"
        onClick={onDismiss}
        className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-lg hover:bg-[var(--bg-surface)]"
      >
        <X size={15} />
      </button>
    </section>
  )
}
