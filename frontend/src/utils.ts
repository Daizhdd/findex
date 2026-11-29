export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  const val = bytes / Math.pow(1024, i)
  return `${val >= 100 || i === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[i]}`
}

export function formatRelativeTime(timestamp: number | null | undefined): string {
  if (!timestamp) return '从未'
  const now = Date.now() / 1000
  const diff = Math.max(0, now - timestamp)
  if (diff < 60) return '刚刚'
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`
  if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`
  if (diff < 86400 * 7) return `${Math.floor(diff / 86400)} 天前`
  const d = new Date(timestamp * 1000)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function formatDateTime(timestamp: number): string {
  const d = new Date(timestamp * 1000)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

export const CATEGORY_STYLE: Record<
  string,
  { label: string; colorVar: string; softVar: string }
> = {
  project: { label: '工程项目', colorVar: 'var(--forest)', softVar: 'var(--forest-soft)' },
  image: { label: '图片素材', colorVar: 'var(--plum)', softVar: 'var(--plum-soft)' },
  document: { label: '文档资料', colorVar: 'var(--cobalt)', softVar: 'var(--cobalt-soft)' },
  design: { label: '设计 & 3D', colorVar: 'var(--accent)', softVar: 'var(--accent-soft)' },
  code: { label: '代码 & 页面', colorVar: 'var(--cobalt)', softVar: 'var(--cobalt-soft)' },
  video: { label: '视频影像', colorVar: 'var(--plum)', softVar: 'var(--plum-soft)' },
  audio: { label: '音频声音', colorVar: 'var(--amber)', softVar: 'var(--amber-soft)' },
  archive: { label: '压缩归档', colorVar: 'var(--ink-secondary)', softVar: 'var(--bg-hover)' },
  installer: { label: '程序安装', colorVar: 'var(--crimson)', softVar: 'var(--crimson-soft)' },
  other: { label: '其他文件', colorVar: 'var(--ink-muted)', softVar: 'var(--bg-hover)' },
}

export const PROJECT_TYPE_LABELS: Record<string, string> = {
  git: 'Git 仓库',
  node: 'Node 工程',
  python: 'Python 工程',
  rust: 'Rust 工程',
  go: 'Go 工程',
  obsidian: 'Obsidian 库',
  'video-project': '剪辑工程',
  'portable-app': '独立软件',
  'protected-unit': '受保护单元',
  dotnet: '.NET 工程',
  java: 'Java 工程',
  cpp: 'C/C++ 工程',
}
