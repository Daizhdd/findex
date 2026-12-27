import { useLayoutEffect, useRef, type KeyboardEvent, type ReactNode } from 'react'
import './inspection.css'

type DialogProps = {
  kind: 'look' | 'mirror' | 'picker' | 'detail' | 'form' | 'collection' | 'assistant' | 'search-tools' | 'tags' | 'auto-rules' | 'transfer' | 'missing' | 'commands' | 'diff'
  label: string
  children: ReactNode
  locked?: boolean
  returnEntryId?: number
  onClose: () => void
  onKeyDown?: (event: KeyboardEvent<HTMLDialogElement>) => void
}

/** Native modality keeps the background inert, even with a nested folder picker. */
export function Dialog({ kind, label, children, locked, returnEntryId, onClose, onKeyDown }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const backdrop = useRef(true)
  const fallback = useRef(returnEntryId)
  useLayoutEffect(() => { fallback.current = returnEntryId }, [returnEntryId])
  useLayoutEffect(() => {
    const dialog = ref.current!
    const previous = document.activeElement
    if (dialog.showModal) dialog.showModal()
    else dialog.setAttribute('open', '')
    const initial = dialog.querySelector<HTMLElement>('[data-initial]') ?? dialog.firstElementChild as HTMLElement
    initial.focus({ preventScroll: true })
    return () => {
      dialog.close?.()
      if (previous instanceof HTMLElement && previous.isConnected && previous !== document.body) {
        previous.focus({ preventScroll: true })
      } else if (fallback.current !== undefined) {
        document.querySelector<HTMLElement>('[data-file-primary="' + fallback.current + '"]')?.focus({ preventScroll: true })
      }
    }
  }, [])

  // A view-specific control (for example HTML source mode) may disappear on navigation.
  useLayoutEffect(() => {
    if (document.activeElement === document.body) {
      const panel = ref.current?.firstElementChild as HTMLElement | undefined
      panel?.focus({ preventScroll: true })
    }
  }, [returnEntryId])

  const keys = (event: KeyboardEvent<HTMLDialogElement>) => {
    if (event.defaultPrevented || event.nativeEvent.isComposing) return
    if (event.key === 'Escape') {
      event.preventDefault()
      event.stopPropagation()
      if (!locked && !event.repeat) onClose()
      return
    }
    if (event.key === 'Tab') {
      // Keep the tab cycle in the panel rather than visiting browser chrome.
      const focusable = Array.from(event.currentTarget.querySelectorAll<HTMLElement>(
        'button,input,select,textarea,a[href],[tabindex],iframe,audio[controls],video[controls]',
      )).filter(node => node.tabIndex >= 0 && !node.matches(':disabled') &&
        !node.closest('[hidden],[inert]') && getComputedStyle(node).display !== 'none')
      const first = focusable[0]
      const last = focusable.at(-1)
      if (!first || !focusable.includes(document.activeElement as HTMLElement) ||
          document.activeElement === (event.shiftKey ? first : last)) {
        event.preventDefault()
        ;(event.shiftKey ? last : first)?.focus()
      }
      return
    }
    onKeyDown?.(event)
  }

  return (
    <dialog
      ref={ref} role="dialog" aria-modal="true" aria-label={label}
      className={'fx-dialog fx-' + kind}
      onKeyDown={keys}
      onCancel={(e) => { e.preventDefault(); if (!locked) onClose() }}
      onPointerDown={(e) => { backdrop.current = e.target === e.currentTarget }}
      onClick={(e) => {
        if (!locked && backdrop.current && e.target === e.currentTarget) onClose()
      }}
    >
      <div className="fx-panel" tabIndex={-1}>
        {children}
      </div>
    </dialog>
  )
}
