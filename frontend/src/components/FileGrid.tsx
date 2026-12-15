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

export function FileGrid(props: FileBrowserProps) {
  const { primary, currentId } = useFileNavigation(props)
  const { entries, selectedId, onQuickLook, onReveal, onToggleStar } = props

  return (
    <div className={styles.browser}>
      <ul className={styles.grid} data-file-view="grid" aria-label="文件网格">
        {entries.map((entry, index) => (
          <li key={entry.id} className={styles.card} data-selected={entry.id === selectedId}>
            <button {...primary(entry, index)} className={styles.select}>
              <span className={styles.stage}>
                <FileArtwork entry={entry} />
                <ProjectInfo entry={entry} />
              </span>
              <span className={styles.caption}>
                <FileName entry={entry} />
                <span className={styles.foot}>
                  <FileStats entry={entry} />
                  <FileTags entry={entry} />
                </span>
              </span>
            </button>
            <FileActions
              entry={entry}
              active={entry.id === currentId}
              onQuickLook={onQuickLook}
              onReveal={onReveal}
              onToggleStar={onToggleStar}
            />
          </li>
        ))}
      </ul>
    </div>
  )
}
