import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { AgentConnection, AgentEventPayload, AgentSummary } from '../components/agentTypes'

export function useAgentEvents(
  overview: AgentSummary | undefined,
  onUpdate: (event: AgentEventPayload) => void,
  onResync: () => void,
) {
  const [connection, setConnection] = useState<AgentConnection>('connecting')
  const [summary, setSummary] = useState<AgentSummary>()
  const lastRevisionRef = useRef<number | undefined>(undefined)
  const handlers = useRef({ onUpdate, onResync, overview })
  useLayoutEffect(() => {
    handlers.current = { onUpdate, onResync, overview }
  }, [onUpdate, onResync, overview])

  useEffect(() => {
    let source: EventSource
    let retry: number | undefined
    let delay = 1000

    function receive(event: MessageEvent<string>) {
      let payload: AgentSummary | AgentEventPayload
      try {
        payload = JSON.parse(event.data)
      } catch {
        return
      }
      if (!Number.isInteger(payload?.revision) || !Number.isInteger(payload.pending_proposals)) return
      const last = lastRevisionRef.current
      const { revision, pending_proposals } = payload
      if (event.type === 'update') {
        if (last !== undefined && revision <= last) return
        if (!('event_type' in payload) || typeof payload.event_type !== 'string') return
      }
      // A fresh ready snapshot also covers a server restart with a reset counter.
      lastRevisionRef.current = revision
      delay = 1000
      setConnection('connected')
      setSummary({ revision, pending_proposals })
      const previous = handlers.current.overview?.revision
      if (event.type === 'update' && 'event_type' in payload) {
        handlers.current.onUpdate(payload)
      } else if (last !== undefined || (previous !== undefined && previous !== revision)) {
        // A new stream starts with a snapshot. Updates while offline aren't replayed.
        handlers.current.onResync()
      }
    }

    function connect() {
      source = new EventSource('/api/agent/events')
      source.addEventListener('ready', receive)
      source.addEventListener('update', receive)
      source.onerror = () => {
        setConnection('reconnecting')
        // The browser retries transport failures, but stops after a terminal HTTP error.
        if (source.readyState === EventSource.CLOSED) {
          retry = window.setTimeout(connect, delay)
          delay = Math.min(30000, delay * 2)
        }
      }
    }

    function disconnect() {
      window.clearTimeout(retry)
      source.close()
    }
    function restore(event: PageTransitionEvent) {
      if (event.persisted) connect()
    }
    connect()
    window.addEventListener('pagehide', disconnect)
    window.addEventListener('pageshow', restore)
    return () => {
      window.removeEventListener('pagehide', disconnect)
      window.removeEventListener('pageshow', restore)
      disconnect()
    }
  }, [])

  const current = connection === 'connected' ? summary : overview ?? summary
  return { connection, revision: current?.revision, pendingProposals: current?.pending_proposals ?? 0 }
}
