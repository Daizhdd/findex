import {
  FileActions,
  FileArtwork,
  FileName,
  FileStats,
  FileTags,
  MultiSelectCheckbox,
  ProjectInfo,
  useFileNavigation,
  type FileBrowserProps,
} from './FileBrowserParts'
import styles from './FileBrowser.module.css'

export function FileGrid(props: FileBrowserProps) {
  const { primary, currentId } = useFileNavigation(props)
  const {
    entries,
    selectedId,
    onQuickLook,
    onReveal,
    onToggleStar,
    multiSelectedIds,
    isMultiSelectMode = false,
    onToggleMultiSelect,
  } = props
  const hasMultiSelect = Boolean(onToggleMultiSelect)

  return (
    <div className={styles.browser}>
      <ul className={styles.grid} data-file-view="grid" aria-label="文件网格">
        {entries.map((entry, index) => {
          const isMultiSelected = multiSelectedIds?.has(entry.id) ?? false
          return (
            <li
              key={entry.id}
              className={styles.card}
              data-selected={entry.id === selectedId}
              data-multi-selected={isMultiSelected}
              data-multi-mode={isMultiSelectMode ? 'true' : undefined}
              data-has-multiselect={hasMultiSelect ? 'true' : undefined}
            >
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
              {hasMultiSelect && (
                <MultiSelectCheckbox
                  checked={isMultiSelected}
                  active={entry.id === currentId}
                  label={`${isMultiSelected ? '取消选择' : '选择'}：${entry.name}`}
                  title={isMultiSelected ? '取消多选' : '加入多选'}
                  className={styles.cardCheck}
                  onToggle={() => onToggleMultiSelect!(entry.id)}
                />
              )}
              <FileActions
                entry={entry}
                active={entry.id === currentId}
                onQuickLook={onQuickLook}
                onReveal={onReveal}
                onToggleStar={onToggleStar}
              />
            </li>
          )
        })}
      </ul>
    </div>
  )
}
