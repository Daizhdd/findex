import type { EntryItem } from '../types'
import { CATEGORY_STYLE, formatBytes, formatDateTime, formatRelativeTime } from '../utils'
import {
  FileActions,
  FileArtwork,
  FileName,
  FileStats,
  FileTags,
  ProjectInfo,
  useFileNavigation,
  type FileBrowserProps,
} from './FileBrowserParts'
import styles from './FileBrowser.module.css'

interface FileListProps extends FileBrowserProps {
  onOpen: (entry: EntryItem) => void
}

export function FileList(props: FileListProps) {
  const { primary, currentId } = useFileNavigation(props)
  const { entries, selectedId, onQuickLook, onReveal, onToggleStar, onOpen } = props

  return (
    <div className={styles.browser}>
      <table className={styles.table} data-file-view="list" aria-label="文件列表">
        <thead>
          <tr>
            <th scope="col">名称</th>
            <th scope="col" className={styles.category}>类型</th>
            <th scope="col" className={styles.labels}>标签</th>
            <th scope="col" className={styles.size}>大小</th>
            <th scope="col" className={styles.date}>修改时间</th>
            <th scope="col" className={styles.tools}>操作</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry, index) => (
            <tr key={entry.id} className={styles.row} data-selected={entry.id === selectedId}>
              <td>
                <button {...primary(entry, index)} className={styles.select}>
                  <span className={styles.mini}>
                    <FileArtwork entry={entry} small />
                  </span>
                  <span className={styles.description}>
                    <FileName entry={entry} />
                    <FileStats entry={entry} />
                  </span>
                  <ProjectInfo entry={entry} />
                </button>
              </td>
              <td className={styles.category}>
                {(CATEGORY_STYLE[entry.category] ?? CATEGORY_STYLE.other).label}
              </td>
              <td className={styles.labels}>
                <FileTags entry={entry} />
              </td>
              <td className={styles.size}>{formatBytes(entry.size)}</td>
              <td className={styles.date} title={formatDateTime(entry.mtime)}>
                {formatRelativeTime(entry.mtime)}
              </td>
              <td className={styles.tools}>
                <FileActions
                  entry={entry}
                  active={entry.id === currentId}
                  onQuickLook={onQuickLook}
                  onReveal={onReveal}
                  onToggleStar={onToggleStar}
                  onOpen={onOpen}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
