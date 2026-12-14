import { useCallback, useEffect, useState } from 'react'

export default function usePollingResource(path, request) {
  const [result, setResult] = useState(null)
  const [version, setVersion] = useState(0)
  const reload = useCallback(() => setVersion(value => value + 1), [])

  useEffect(() => {
    if (path == null) return
    const controller = new AbortController()
    let timer

    async function read() {
      try {
        const data = await request(path, { signal: controller.signal })
        if (!controller.signal.aborted) setResult({ path, data, error: '' })
      } catch (error) {
        if (!controller.signal.aborted) {
          setResult(previous => ({
            path,
            data: previous?.path === path ? previous.data : null,
            error: error.message,
            unavailable: error.unavailable === true,
          }))
        }
      }
      if (!controller.signal.aborted) timer = window.setTimeout(read, 4000)
    }

    read()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [path, request, version])

  return {
    data: result?.path === path ? result?.data : null,
    error: result?.path === path ? result?.error : '',
    unavailable: path != null && result?.path === path && result.unavailable === true,
    reload,
  }
}
