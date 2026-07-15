import { useEffect, useState } from 'react'
import type { LiveSnapshot } from '../api/types'

const BASE: string =
  (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? 'http://localhost:8000/api/v1'

interface SSEState {
  data: LiveSnapshot | null
  connected: boolean
}

/**
 * Subscribe to a Server-Sent Events endpoint. `EventSource` auto-reconnects on
 * transient errors; `connected` reflects the current link so the UI can show a
 * "reconnecting" state instead of freezing.
 */
export function useSSE(path: string): SSEState {
  const [state, setState] = useState<SSEState>({ data: null, connected: false })

  useEffect(() => {
    const source = new EventSource(`${BASE}${path}`)
    source.onopen = () => setState((s) => ({ ...s, connected: true }))
    source.onmessage = (event: MessageEvent<string>) => {
      try {
        const data = JSON.parse(event.data) as LiveSnapshot
        setState({ data, connected: true })
      } catch {
        // ignore malformed frames
      }
    }
    source.onerror = () => setState((s) => ({ ...s, connected: false }))
    return () => source.close()
  }, [path])

  return state
}
