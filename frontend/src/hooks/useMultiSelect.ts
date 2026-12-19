import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

export interface UseMultiSelectOptions {
  /** 当可见列表变化（筛选/翻页/刷新）时，是否自动移除已不在列表中的选中 ID，默认 true */
  pruneOnChange?: boolean
}

export interface MultiSelectClickEvent {
  ctrlKey?: boolean
  metaKey?: boolean
  shiftKey?: boolean
}

export interface UseMultiSelectResult {
  selectedIds: Set<number>
  selectedList: number[]
  selectedCount: number
  isMultiSelectMode: boolean
  lastAnchorId: number | null
  isSelected: (id: number) => boolean
  toggleOne: (id: number) => void
  handleItemClick: (id: number, e: MultiSelectClickEvent) => boolean
  selectRangeTo: (id: number, additive?: boolean) => void
  selectAll: () => void
  invertSelection: () => void
  clearSelection: () => void
  setSelectedIds: React.Dispatch<React.SetStateAction<Set<number>>>
  setLastAnchorId: (id: number | null) => void
  pruneSelection: () => void
}

interface SelectionState {
  ids: Set<number>
  anchorId: number | null
}

const EMPTY_STATE: SelectionState = {
  ids: new Set(),
  anchorId: null,
}

export function useMultiSelect(
  orderedIds: number[],
  options: UseMultiSelectOptions = {},
): UseMultiSelectResult {
  const { pruneOnChange = true } = options

  // 合并选中集合与锚点为单一原子状态，保证 React StrictMode 下updater 纯净且绝无状态撕裂
  const [state, setState] = useState<SelectionState>(EMPTY_STATE)

  const orderedIdsRef = useRef<number[]>(orderedIds)
  orderedIdsRef.current = orderedIds

  const indexMap = useMemo(() => {
    const map = new Map<number, number>()
    for (let i = 0; i < orderedIds.length; i += 1) {
      if (!map.has(orderedIds[i])) {
        map.set(orderedIds[i], i)
      }
    }
    return map
  }, [orderedIds])

  const indexMapRef = useRef<Map<number, number>>(indexMap)
  indexMapRef.current = indexMap

  const setLastAnchorId = useCallback((id: number | null) => {
    setState((prev) => (prev.anchorId === id ? prev : { ids: prev.ids, anchorId: id }))
  }, [])

  const setSelectedIds: React.Dispatch<React.SetStateAction<Set<number>>> = useCallback(
    (action) => {
      setState((prev) => {
        const nextIds = typeof action === 'function' ? action(prev.ids) : action
        const nextAnchor = nextIds.size === 0 ? null : prev.anchorId
        return { ids: nextIds, anchorId: nextAnchor }
      })
    },
    [],
  )

  const pruneSelection = useCallback(() => {
    const valid = indexMapRef.current
    setState((prev) => {
      if (prev.ids.size === 0 && prev.anchorId === null) return prev
      let idsChanged = false
      const nextIds = new Set<number>()
      prev.ids.forEach((id) => {
        if (valid.has(id)) {
          nextIds.add(id)
        } else {
          idsChanged = true
        }
      })
      const nextAnchor = prev.anchorId !== null && valid.has(prev.anchorId) ? prev.anchorId : null
      const anchorChanged = nextAnchor !== prev.anchorId
      if (!idsChanged && !anchorChanged) return prev
      return {
        ids: idsChanged ? nextIds : prev.ids,
        anchorId: nextAnchor,
      }
    })
  }, [])

  useEffect(() => {
    if (pruneOnChange) {
      pruneSelection()
    }
  }, [indexMap, pruneOnChange, pruneSelection])

  const isSelected = useCallback((id: number) => state.ids.has(id), [state.ids])

  const toggleOne = useCallback((id: number) => {
    setState((prev) => {
      const nextIds = new Set(prev.ids)
      if (nextIds.has(id)) {
        nextIds.delete(id)
      } else {
        nextIds.add(id)
      }
      return {
        ids: nextIds,
        anchorId: nextIds.size === 0 ? null : id,
      }
    })
  }, [])

  const selectRangeTo = useCallback((targetId: number, additive = false) => {
    const ids = orderedIdsRef.current
    const map = indexMapRef.current
    const targetIdx = map.get(targetId)

    setState((prev) => {
      if (targetIdx === undefined) {
        const nextIds = additive ? new Set(prev.ids) : new Set<number>()
        nextIds.add(targetId)
        return { ids: nextIds, anchorId: targetId }
      }

      const anchorIdx = prev.anchorId !== null ? map.get(prev.anchorId) : undefined
      if (anchorIdx === undefined) {
        const nextIds = additive ? new Set(prev.ids) : new Set<number>()
        nextIds.add(targetId)
        return { ids: nextIds, anchorId: targetId }
      }

      const start = Math.min(anchorIdx, targetIdx)
      const end = Math.max(anchorIdx, targetIdx)
      const nextIds = additive ? new Set(prev.ids) : new Set<number>()
      for (let i = start; i <= end; i += 1) {
        nextIds.add(ids[i])
      }
      // 保持 anchorId 不变，便于连续 Shift+Click 向上/向下微调范围
      return { ids: nextIds, anchorId: prev.anchorId }
    })
  }, [])

  const handleItemClick = useCallback(
    (id: number, e: MultiSelectClickEvent): boolean => {
      const hasShift = Boolean(e.shiftKey)
      const hasMod = Boolean(e.ctrlKey || e.metaKey)

      if (hasShift) {
        selectRangeTo(id, hasMod)
        return true
      }

      if (hasMod) {
        toggleOne(id)
        return true
      }

      return false
    },
    [selectRangeTo, toggleOne],
  )

  const selectAll = useCallback(() => {
    const ids = orderedIdsRef.current
    if (ids.length === 0) return
    const map = indexMapRef.current
    setState((prev) => ({
      ids: new Set(ids),
      anchorId: prev.anchorId !== null && map.has(prev.anchorId) ? prev.anchorId : ids[0],
    }))
  }, [])

  const invertSelection = useCallback(() => {
    const ids = orderedIdsRef.current
    if (ids.length === 0) return
    setState((prev) => {
      const nextIds = new Set<number>()
      for (let i = 0; i < ids.length; i += 1) {
        const id = ids[i]
        if (!prev.ids.has(id)) {
          nextIds.add(id)
        }
      }
      let nextAnchor: number | null = null
      if (nextIds.size > 0) {
        if (prev.anchorId !== null && nextIds.has(prev.anchorId)) {
          nextAnchor = prev.anchorId
        } else {
          nextAnchor = ids.find((id) => nextIds.has(id)) ?? null
        }
      }
      return { ids: nextIds, anchorId: nextAnchor }
    })
  }, [])

  const clearSelection = useCallback(() => {
    setState((prev) => (prev.ids.size === 0 && prev.anchorId === null ? prev : EMPTY_STATE))
  }, [])

  // 按当前可见列表顺序输出，若 pruneOnChange=false 且存在不可见 ID 则附在末尾
  const selectedList = useMemo(() => {
    if (state.ids.size === 0) return []
    const result: number[] = []
    const seen = new Set<number>()
    for (let i = 0; i < orderedIds.length; i += 1) {
      const id = orderedIds[i]
      if (state.ids.has(id) && !seen.has(id)) {
        seen.add(id)
        result.push(id)
      }
    }
    if (result.length < state.ids.size) {
      state.ids.forEach((id) => {
        if (!seen.has(id)) {
          result.push(id)
        }
      })
    }
    return result
  }, [orderedIds, state.ids])

  return {
    selectedIds: state.ids,
    selectedList,
    selectedCount: state.ids.size,
    isMultiSelectMode: state.ids.size > 0,
    lastAnchorId: state.anchorId,
    isSelected,
    toggleOne,
    handleItemClick,
    selectRangeTo,
    selectAll,
    invertSelection,
    clearSelection,
    setSelectedIds,
    setLastAnchorId,
    pruneSelection,
  }
}
