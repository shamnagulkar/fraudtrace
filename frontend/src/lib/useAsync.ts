import { useEffect, useState } from 'react'

/**
 * Runs an async loader when `key` changes and keeps only the answer for the current key.
 * While the answer for a new key is on its way, `loading` is true.
 */
export function useAsync<T>(load: () => Promise<T>, key: string | number) {
  const [state, setState] = useState<{ key?: string | number; data?: T; error?: string }>({})
  useEffect(() => {
    let live = true
    load().then((data) => live && setState({ key, data }))
      .catch((e: unknown) => live && setState({ key, error: e instanceof Error ? e.message : String(e) }))
    return () => { live = false }
    // oxlint-disable-next-line react-hooks/exhaustive-deps -- reload only when the key changes
  }, [key])
  return state.key === key ? { data: state.data, error: state.error, loading: false } : { loading: true as const }
}
