import { useCallback, useEffect, useRef, useState } from 'react'
import { readError } from '../services/api'

/**
 * Data-fetching hook that always yields the three states every page must
 * handle: loading, error, empty/loaded (spec section 33).
 */
export function useApi(fetcher, deps = [], { immediate = true } = {}) {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(immediate)
  const [error, setError] = useState(null)
  const mounted = useRef(true)

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  const run = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await fetcher()
      if (mounted.current) setData(response?.data ?? response)
      return response?.data
    } catch (err) {
      if (mounted.current) setError(readError(err))
      return null
    } finally {
      if (mounted.current) setLoading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  useEffect(() => {
    if (immediate) run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run, immediate])

  return { data, loading, error, refetch: run, setData }
}

/** Debounce a fast-changing value (search boxes) so we don't hammer the API. */
export function useDebounced(value, delay = 350) {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return debounced
}
