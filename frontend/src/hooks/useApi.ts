import { useEffect, useState } from 'react'

export interface AsyncState<T> {
  data: T | null
  loading: boolean
  error: string | null
}

/**
 * Run `fetcher` on mount and whenever `deps` change, with abort-on-unmount.
 * Returns loading/error/data so views can render proper states (never a blank
 * screen when the backend is down).
 */
export function useApi<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: unknown[],
): AsyncState<T> {
  const [state, setState] = useState<AsyncState<T>>({ data: null, loading: true, error: null })

  useEffect(() => {
    const controller = new AbortController()
    let active = true
    setState((prev) => ({ data: prev.data, loading: true, error: null }))

    fetcher(controller.signal)
      .then((data) => {
        if (active) setState({ data, loading: false, error: null })
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (active) {
          setState({
            data: null,
            loading: false,
            error: err instanceof Error ? err.message : 'Unknown error',
          })
        }
      })

    return () => {
      active = false
      controller.abort()
    }
    // eslint-disable-next-line
  }, deps)

  return state
}
