import type { EntryItem } from '../types'
import { CATEGORY_STYLE, formatBytes, formatDateTime, formatRelativeTime } from '../utils'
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

export interface FileListProps extends FileBrowserProps {
  onOpen: (entry: EntryItem) => void
  onSelectAll?: () => void
  onClearSelection?: () => void
}

export function FileList(props: FileListProps) {
  const { primary, currentId } = useFileNavigation(props)
  const {
    entries,
    selectedId,
    onQuickLook,
    onReveal,
    onToggleStar,
    onOpen,
    multiSelectedIds,
    isMultiSelectMode = false,
    onToggleMultiSelect,
    onSelectAll,
    onClearSelection,
  } = props
  const hasMultiSelect = Boolean(onToggleMultiSelect)
  const selectedInViewCount = hasMultiSelect && multiSelectedIds
    ? entries.reduce((acc, entry) => acc + (multiSelectedIds.has(entry.id) ? 1 : 0), 0)
    : 0
  const allChecked = entries.length > 0 && selectedInViewCount === entries.length
  const someChecked = selectedInViewCount > 0 && !allChecked
  const canToggleAll = entries.length > 0 && Boolean(allChecked ? onClearSelection : onSelectAll)

  return (
    <div className={styles.browser}>
      <table className={styles.table} data-file-view="list" aria-label="文件列表">
        <thead>
          <tr>
            {hasMultiSelect && (
              <th scope="col" className={styles.checkCol}>
                <MultiSelectCheckbox
                  checked={allChecked}
                  indeterminate={someChecked}
                  disabled={!canToggleAll}
                  label={allChecked ? '取消全选当前页' : '全选当前页'}
                  title={allChecked ? '取消全选当前页' : someChecked ? `全选当前页（已选 ${selectedInViewCount}/${entries.length}）` : '全选当前页'}
                  className={styles.rowCheck}
                  onToggle={() => {
                    if (allChecked) onClearSelection?.()
                    else onSelectAll?.()
                  }}
                />
              </th>
            )}
            <th scope="col">名称</th>
            <th scope="col" className={styles.category}>类型</th>
            <th scope="col" className={styles.labels}>标签</th>
            <th scope="col" className={styles.size}>大小</th>
            <th scope="col" className={styles.date}>修改时间</th>
            <th scope="col" className={styles.tools}>操作</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry, index) => {
            const isMultiSelected = multiSelectedIds?.has(entry.id) ?? false
            return (
              <tr
                key={entry.id}
                className={styles.row}
                data-selected={entry.id === selectedId}
                data-multi-selected={isMultiSelected}
                data-multi-mode={isMultiSelectMode ? 'true' : undefined}
                data-has-multiselect={hasMultiSelect ? 'true' : undefined}
              >
                {hasMultiSelect && (
                  <td className={styles.checkCol}>
                    <MultiSelectCheckbox
                      checked={isMultiSelected}
                      active={entry.id === currentId}
                      label={`${isMultiSelected ? '取消选择' : '选择'}：${entry.name}`}
                      title={isMultiSelected ? '取消多选' : '加入多选'}
                      className={styles.rowCheck}
                      onToggle={() => onToggleMultiSelect!(entry.id)}
                    />
                  </td>
                )}
                <td className={styles.nameCell}>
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
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
