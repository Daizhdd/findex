import { useEffect, useState } from 'react'
import { api } from './api'
import type { EntryItem, FilePreviewData } from './types'

export function useEntryPreview(entry: EntryItem) {
  const [preview, setPreview] = useState<FilePreviewData | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    setPreview(null)
    api.getEntryPreview(entry.id, signal)
      .then((result) => {
        if (!signal.aborted) setPreview(result)
      })
      .catch((err) => {
        if (!signal.aborted) {
          setPreview({ kind: 'none', reason: err instanceof Error ? err.message : '预览加载失败' })
        }
      })
    return () => controller.abort()
  }, [entry.id, entry.mtime, entry.size, entry.quick_hash])
  return preview
}
