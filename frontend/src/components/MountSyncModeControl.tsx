import { Clock, Hand, Radio, type LucideIcon } from 'lucide-react'
import './inspection.css'

export type SyncMode = 'realtime' | 'interval' | 'manual'

export const SYNC_INTERVAL_PRESETS = [15, 30, 60, 360] as const

export function formatSyncModeLabel(mode: SyncMode, intervalMinutes = 30): string {
  const safeMinutes = normalizeInterval(intervalMinutes)
  switch (mode) {
    case 'realtime':
      return '实时监听'
    case 'interval':
      return safeMinutes >= 60 && safeMinutes % 60 === 0
        ? `每 ${safeMinutes / 60} 小时同步`
        : `每 ${safeMinutes} 分钟同步`
    case 'manual':
      return '仅手动同步'
  }
}

export function formatSyncModeShort(mode: SyncMode, intervalMinutes = 30): string {
  const safeMinutes = normalizeInterval(intervalMinutes)
  switch (mode) {
    case 'realtime':
      return ''
    case 'interval':
      return safeMinutes >= 60 && safeMinutes % 60 === 0
        ? `每 ${safeMinutes / 60}h 同步`
        : `每 ${safeMinutes}m 同步`
    case 'manual':
      return '仅手动同步'
  }
}

export interface MountSyncModeControlProps {
  mode: SyncMode
  intervalMinutes: number
  onChange: (mode: SyncMode, intervalMinutes: number) => void
  variant?: 'compact' | 'card'
  title?: string
  description?: string
  disabled?: boolean
}

const DEFAULT_TITLE = '同步方式'
const DEFAULT_DESCRIPTION =
  '实时监听适合日常小目录；大盘或整块磁盘推荐定时或手动同步，避免后台频繁读写占用资源。'

const MODE_OPTIONS: ReadonlyArray<{
  value: SyncMode
  compactLabel: string
  cardLabel: string
  Icon: LucideIcon
}> = [
  { value: 'realtime', compactLabel: '实时', cardLabel: '实时监听', Icon: Radio },
  { value: 'interval', compactLabel: '定时', cardLabel: '定时同步', Icon: Clock },
  { value: 'manual', compactLabel: '手动', cardLabel: '仅手动', Icon: Hand },
]

function normalizeInterval(intervalMinutes: number): number {
  if (!Number.isFinite(intervalMinutes) || intervalMinutes <= 0) return 30
  return Math.round(intervalMinutes)
}

function formatIntervalCompact(minutes: number): string {
  return minutes >= 60 && minutes % 60 === 0
    ? `${minutes / 60}小时`
    : `${minutes}分`
}

function formatIntervalLong(minutes: number): string {
  return minutes >= 60 && minutes % 60 === 0
    ? `${minutes / 60} 小时`
    : `${minutes} 分钟`
}

function formatCompactStatus(mode: SyncMode, intervalMinutes: number): string {
  switch (mode) {
    case 'realtime':
      return '实时监听'
    case 'interval':
      return `每 ${formatIntervalLong(intervalMinutes)}`
    case 'manual':
      return '仅手动'
  }
}

function formatModeHint(mode: SyncMode, intervalMinutes: number): string {
  switch (mode) {
    case 'realtime':
      return '实时监听文件增删改'
    case 'interval':
      return `每隔 ${formatIntervalLong(intervalMinutes)}在后台自动增量同步`
    case 'manual':
      return '仅在点击「重新扫描」或「同步全部」时更新'
  }
}

export function MountSyncModeControl({
  mode,
  intervalMinutes,
  onChange,
  variant = 'card',
  title,
  description,
  disabled = false,
}: MountSyncModeControlProps) {
  const heading = title ?? DEFAULT_TITLE
  const desc = description ?? DEFAULT_DESCRIPTION
  const safeInterval = normalizeInterval(intervalMinutes)

  const handleModeSelect = (nextMode: SyncMode) => {
    if (disabled) return
    onChange(nextMode, safeInterval)
  }

  const handleIntervalSelect = (minutes: number) => {
    if (disabled) return
    onChange('interval', minutes)
  }

  if (variant === 'compact') {
    const statusText = formatCompactStatus(mode, safeInterval)

    return (
      <div
        className={`space-y-1.5 px-1.5 py-1.5 ${disabled ? 'opacity-60' : ''}`}
      >
        <div className="flex min-w-0 items-center justify-between gap-2 text-[11px] leading-tight">
          <span className="truncate font-medium text-[var(--ink-secondary)]">
            {heading}
          </span>
          <span
            className={`shrink-0 whitespace-nowrap font-mono-num ${
              mode === 'realtime' ? 'text-[var(--ink-muted)]' : 'text-[var(--accent)]'
            }`}
          >
            {statusText}
          </span>
        </div>

        <div
          role="group"
          aria-label={heading}
          className="grid grid-cols-3 gap-0.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5"
        >
          {MODE_OPTIONS.map(({ value, compactLabel, cardLabel, Icon }) => {
            const active = mode === value
            return (
              <button
                key={value}
                type="button"
                aria-pressed={active}
                aria-label={cardLabel}
                title={cardLabel}
                disabled={disabled}
                onClick={() => handleModeSelect(value)}
                className={`inline-flex min-w-0 items-center justify-center gap-1 whitespace-nowrap rounded-md px-1 py-1 text-[11.5px] font-medium leading-tight transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[var(--focus-ring)] disabled:cursor-not-allowed ${
                  active
                    ? 'bg-[var(--bg-elevated)] text-[var(--ink-primary)] shadow-[0_1px_3px_rgb(0_0_0_/_12%)]'
                    : 'text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]'
                }`}
              >
                <Icon
                  size={12}
                  aria-hidden="true"
                  className={active ? 'shrink-0 text-[var(--accent)]' : 'shrink-0'}
                />
                <span>{compactLabel}</span>
              </button>
            )
          })}
        </div>

        {mode === 'interval' && (
          <div
            role="group"
            aria-label="同步周期"
            className="grid grid-cols-4 gap-0.5 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-0.5"
          >
            {SYNC_INTERVAL_PRESETS.map((minutes) => {
              const active = safeInterval === minutes
              const label = formatIntervalCompact(minutes)
              return (
                <button
                  key={minutes}
                  type="button"
                  aria-pressed={active}
                  aria-label={`每 ${formatIntervalLong(minutes)}同步`}
                  disabled={disabled}
                  onClick={() => handleIntervalSelect(minutes)}
                  className={`min-w-0 whitespace-nowrap rounded-md px-0.5 py-1 text-[10.5px] font-medium leading-tight tabular-nums transition-colors focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-[var(--focus-ring)] disabled:cursor-not-allowed ${
                    active
                      ? 'bg-[var(--accent-soft)] text-[var(--accent)]'
                      : 'text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]'
                  }`}
                >
                  {label}
                </button>
              )
            })}
          </div>
        )}
      </div>
    )
  }

  return (
    <div
      className={`min-w-0 space-y-2.5 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 ${
        disabled ? 'opacity-60' : ''
      }`}
    >
      <div className="space-y-1">
        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
          <span className="text-[12.5px] font-semibold text-[var(--ink-primary)]">
            {heading}
          </span>
          <span className="shrink-0 whitespace-nowrap text-[11.5px] font-medium text-[var(--accent)] font-mono-num">
            {formatSyncModeLabel(mode, safeInterval)}
          </span>
        </div>
        <p className="fx-sub text-[11.5px] leading-snug">{desc}</p>
      </div>

      <div role="group" aria-label={heading} className="fx-options">
        {MODE_OPTIONS.map(({ value, cardLabel, Icon }) => {
          const active = mode === value
          return (
            <button
              key={value}
              type="button"
              aria-pressed={active}
              aria-label={cardLabel}
              disabled={disabled}
              onClick={() => handleModeSelect(value)}
              className="fx-btn flex-1 whitespace-nowrap"
              style={{ paddingInline: 6 }}
            >
              <Icon
                size={13}
                aria-hidden="true"
                className={`shrink-0 max-[359px]:hidden ${active ? 'text-[var(--accent)]' : ''}`}
              />
              <span>{cardLabel}</span>
            </button>
          )
        })}
      </div>

      {mode === 'interval' && (
        <div className="space-y-1.5">
          <div className="text-[11.5px] font-medium text-[var(--ink-secondary)]">
            同步周期
          </div>
          <div
            role="group"
            aria-label="同步周期"
            className="grid grid-cols-2 gap-1.5 min-[340px]:grid-cols-4"
          >
            {SYNC_INTERVAL_PRESETS.map((minutes) => {
              const active = safeInterval === minutes
              const label = formatIntervalLong(minutes)
              return (
                <button
                  key={minutes}
                  type="button"
                  aria-pressed={active}
                  aria-label={`每 ${label}同步`}
                  disabled={disabled}
                  onClick={() => handleIntervalSelect(minutes)}
                  className={`inline-flex min-h-[30px] min-w-0 items-center justify-center whitespace-nowrap rounded-lg border px-2 py-1 text-[11.5px] font-medium tabular-nums transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--focus-ring)] disabled:cursor-not-allowed ${
                    active
                      ? 'border-[var(--accent)] bg-[var(--accent-soft)] text-[var(--accent)]'
                      : 'border-[var(--border-subtle)] bg-[var(--bg-elevated)] text-[var(--ink-secondary)] hover:border-[var(--border-strong)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]'
                  }`}
                >
                  {label}
                </button>
              )
            })}
          </div>
        </div>
      )}

      <p className="flex items-start gap-1.5 text-[11.5px] leading-snug text-[var(--ink-secondary)]">
        <span
          aria-hidden="true"
          className={`mt-[5px] size-1.5 shrink-0 rounded-full ${
            mode === 'realtime'
              ? 'bg-[var(--forest)]'
              : mode === 'interval'
                ? 'bg-[var(--accent)]'
                : 'bg-[var(--ink-muted)]'
          }`}
        />
        <span className="min-w-0">{formatModeHint(mode, safeInterval)}</span>
      </p>
    </div>
  )
}
